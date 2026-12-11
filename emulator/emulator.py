import argparse
import asyncio
import datetime as dt
import io
import logging
import os
import random
import signal
import sys
import time

import aiohttp
import yaml

log = logging.getLogger("emulator")

TYPES = ("temperature", "humidity", "light", "camera")
SCALAR_RANGE_MS = (20, 100)
CAMERA_RANGE_MS = (10_000, 30_000)
DEFAULT_UNITS = {"temperature": "°C", "humidity": "%", "light": "lx", "camera": "bytes"}

def load_config(path):
    cfg = {}
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
    elif path and path != "config.yaml":
        raise SystemExit("config file not found: %s" % path)
    cfg["base_url"] = os.environ.get("BASE_URL", cfg.get("base_url", ""))
    cfg["api_key"] = os.environ.get("API_KEY", cfg.get("api_key", ""))
    cfg["run_seconds"] = float(os.environ.get("RUN_SECONDS", cfg.get("run_seconds", 0)))
    cfg["log_interval_seconds"] = float(cfg.get("log_interval_seconds", 5))
    cfg["max_in_flight"] = int(cfg.get("max_in_flight", 200))
    cfg.setdefault("sensors", [])
    validate_config(cfg)
    cfg["base_url"] = cfg["base_url"].rstrip("/")
    return cfg

def validate_config(cfg):
    problems = []
    if not cfg["base_url"].startswith(("http://", "https://")):
        problems.append("base_url must start with http:// or https:// (set BASE_URL or config.yaml)")
    if not cfg["api_key"]:
        problems.append("api_key is empty (set API_KEY or config.yaml)")
    if not cfg["sensors"]:
        problems.append("no sensors configured")
    ids = set()
    for s in cfg["sensors"]:
        sid = s.get("sensor_id")
        if not sid or sid in ids:
            problems.append("sensor_id missing or duplicated: %r" % sid)
        ids.add(sid)
        if s.get("sensor_type") not in TYPES:
            problems.append("%s: sensor_type must be one of %s" % (sid, ", ".join(TYPES)))
            continue
        lo, hi = CAMERA_RANGE_MS if s["sensor_type"] == "camera" else SCALAR_RANGE_MS
        if not isinstance(s.get("interval_ms"), (int, float)) or not lo <= s["interval_ms"] <= hi:
            problems.append("%s: interval_ms must be in [%d, %d]" % (sid, lo, hi))
    if problems:
        raise SystemExit("Invalid configuration:\n  - " + "\n  - ".join(problems))

class Signal:

    PARAMS = {
        "temperature": (21.0, 0.05, 15.0, 30.0, lambda v: v + random.choice((-1, 1)) * 15),
        "humidity": (55.0, 0.15, 30.0, 80.0, lambda v: 105.0),
        "light": (500.0, 4.0, 100.0, 1000.0, lambda v: v + 60000.0),
    }

    def __init__(self, sensor_type, spike_probability=0.002):
        self.base, self.step, self.lo, self.hi, self.spike = self.PARAMS[sensor_type]
        self.value = self.base + random.uniform(-2, 2)
        self.spike_probability = spike_probability

    def next(self):
        self.value = min(self.hi, max(self.lo, self.value + random.gauss(0, self.step)))
        if random.random() < self.spike_probability:
            return round(self.spike(self.value), 3)
        return round(self.value, 3)

def now_iso():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

def make_jpeg(label):
    from PIL import Image, ImageDraw
    w, h = 640, 480
    img = Image.new("RGB", (w, h))
    px = img.load()
    shift = random.randint(0, 255)
    for y in range(h):
        for x in range(0, w):
            px[x, y] = ((x * 255 // w + shift) % 256, y * 255 // h, (x + y + shift) % 256)
    ImageDraw.Draw(img).text((10, 10), label, fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=70)
    return buf.getvalue()

class Stats:
    def __init__(self):
        self.sent = 0
        self.errors = 0
        self.by_sensor = {}
        self.first_errors = 0

    def ok(self, sid):
        self.sent += 1
        self.by_sensor.setdefault(sid, [0, 0])[0] += 1

    def fail(self, sid, reason):
        self.errors += 1
        self.by_sensor.setdefault(sid, [0, 0])[1] += 1
        if self.first_errors < 5:
            self.first_errors += 1
            log.warning("error sensor=%s: %s", sid, reason)

class Emulator:
    def __init__(self, cfg):
        self.cfg = cfg
        self.stats = Stats()
        self.stop = asyncio.Event()
        self.in_flight = 0
        self.headers = {"x-api-key": cfg["api_key"], "content-type": "application/json"}

    async def post_measurement(self, session, sensor, body):
        sid = sensor["sensor_id"]
        try:
            async with session.post(self.cfg["base_url"] + "/ingest", json=body, headers=self.headers) as r:
                if r.status == 202:
                    self.stats.ok(sid)
                else:
                    self.stats.fail(sid, "HTTP %d %s" % (r.status, (await r.text())[:200]))
        except Exception as e:
            self.stats.fail(sid, "%s: %s" % (type(e).__name__, e))
        finally:
            self.in_flight -= 1

    async def run_scalar(self, session, sensor, tasks):
        sig = Signal(sensor["sensor_type"])
        interval = sensor["interval_ms"] / 1000.0
        loop = asyncio.get_running_loop()
        next_t = loop.time()
        while not self.stop.is_set():
            body = {
                "sensor_id": sensor["sensor_id"], "sensor_type": sensor["sensor_type"],
                "value": sig.next(), "unit": sensor.get("unit", DEFAULT_UNITS[sensor["sensor_type"]]),
                "location": {"lat": sensor["lat"], "lon": sensor["lon"]}, "measured_at": now_iso(),
            }
            if self.in_flight >= self.cfg["max_in_flight"]:
                self.stats.fail(sensor["sensor_id"], "too many requests in flight, measurement dropped")
            else:
                self.in_flight += 1
                t = asyncio.create_task(self.post_measurement(session, sensor, body))
                tasks.add(t)
                t.add_done_callback(tasks.discard)
            next_t += interval
            delay = next_t - loop.time()
            if delay < 0:
                next_t = loop.time()
                delay = 0
            try:
                await asyncio.wait_for(self.stop.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass

    async def run_camera(self, session, sensor):
        sid = sensor["sensor_id"]
        loop = asyncio.get_running_loop()
        while not self.stop.is_set():
            try:
                async with session.post(self.cfg["base_url"] + "/upload-url", json={"sensor_id": sid},
                                        headers=self.headers) as r:
                    if r.status != 200:
                        raise RuntimeError("upload-url HTTP %d %s" % (r.status, (await r.text())[:200]))
                    up = await r.json()
                data = await loop.run_in_executor(None, make_jpeg, "%s %s" % (sid, now_iso()))
                form = aiohttp.FormData()
                for k, v in up["fields"].items():
                    form.add_field(k, v)
                form.add_field("file", data, filename="snapshot.jpg", content_type="image/jpeg")
                async with session.post(up["url"], data=form) as r:
                    if r.status not in (200, 201, 204):
                        raise RuntimeError("S3 upload HTTP %d %s" % (r.status, (await r.text())[:200]))
                body = {
                    "sensor_id": sid, "sensor_type": "camera", "value": len(data),
                    "unit": "bytes", "location": {"lat": sensor["lat"], "lon": sensor["lon"]},
                    "measured_at": now_iso(), "object_key": up["object_key"],
                }
                self.in_flight += 1
                await self.post_measurement(session, sensor, body)
            except Exception as e:
                self.stats.fail(sid, "%s: %s" % (type(e).__name__, e))
            try:
                await asyncio.wait_for(self.stop.wait(), timeout=sensor["interval_ms"] / 1000.0)
            except asyncio.TimeoutError:
                pass

    async def reporter(self):
        started = time.monotonic()
        while True:
            try:
                await asyncio.wait_for(self.stop.wait(), timeout=self.cfg["log_interval_seconds"])
                return
            except asyncio.TimeoutError:
                self.report("running %ds" % (time.monotonic() - started))

    def report(self, prefix):
        log.info("%s: sent=%d errors=%d in_flight=%d | %s", prefix, self.stats.sent, self.stats.errors,
                 self.in_flight, " ".join("%s=%d/%d" % (k, v[0], v[1]) for k, v in sorted(self.stats.by_sensor.items())))

    async def run(self):
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, self.stop.set)
            except NotImplementedError:
                pass
        if self.cfg["run_seconds"] > 0:
            loop.call_later(self.cfg["run_seconds"], self.stop.set)

        tasks = set()
        timeout = aiohttp.ClientTimeout(total=15)
        conn = aiohttp.TCPConnector(limit=self.cfg["max_in_flight"] + 5)
        log.info("starting: %d sensors -> %s", len(self.cfg["sensors"]), self.cfg["base_url"])
        async with aiohttp.ClientSession(timeout=timeout, connector=conn) as session:
            workers = [asyncio.create_task(self.reporter())]
            for s in self.cfg["sensors"]:
                log.info("sensor %s (%s) every %d ms", s["sensor_id"], s["sensor_type"], s["interval_ms"])
                workers.append(asyncio.create_task(
                    self.run_camera(session, s) if s["sensor_type"] == "camera"
                    else self.run_scalar(session, s, tasks)))
            try:
                await self.stop.wait()
            finally:
                self.stop.set()
                await asyncio.gather(*workers, return_exceptions=True)
                if tasks:
                    await asyncio.wait(tasks, timeout=20)
                self.report("FINAL")

def main():
    p = argparse.ArgumentParser(description="IoT sensor emulator")
    p.add_argument("-c", "--config", default=os.environ.get("CONFIG_FILE", "config.yaml"))
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%Y-%m-%d %H:%M:%S")
    cfg = load_config(args.config)
    try:
        asyncio.run(Emulator(cfg).run())
    except KeyboardInterrupt:
        pass
    return 0

if __name__ == "__main__":
    sys.exit(main())

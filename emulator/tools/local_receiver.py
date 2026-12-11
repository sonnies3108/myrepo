import argparse
import asyncio
import collections
import logging
import uuid

from aiohttp import web

TYPES = {"temperature", "humidity", "light", "camera"}
counts = collections.Counter()

def check(body):
    errs = []
    if not isinstance(body, dict):
        return ["body must be an object"]
    for f in ("sensor_id", "unit", "measured_at"):
        if not isinstance(body.get(f), str) or not body[f]:
            errs.append(f)
    if body.get("sensor_type") not in TYPES:
        errs.append("sensor_type")
    if not isinstance(body.get("value"), (int, float)) or isinstance(body.get("value"), bool):
        errs.append("value")
    loc = body.get("location")
    if not isinstance(loc, dict) or not all(isinstance(loc.get(k), (int, float)) for k in ("lat", "lon")):
        errs.append("location")
    if body.get("sensor_type") == "camera" and not body.get("object_key"):
        errs.append("object_key")
    return errs

def make_app(key):
    @web.middleware
    async def auth(request, handler):
        if request.path.startswith("/upload/"):
            return await handler(request)
        if request.headers.get("x-api-key") != key:
            counts["401"] += 1
            return web.json_response({"error": "unauthorized"}, status=401)
        return await handler(request)

    async def ingest(request):
        try:
            body = await request.json()
        except Exception:
            counts["400"] += 1
            return web.json_response({"error": "bad json"}, status=400)
        errs = check(body)
        if errs:
            counts["400"] += 1
            return web.json_response({"error": "validation_failed", "details": errs}, status=400)
        counts[body["sensor_type"]] += 1
        return web.json_response({"message_id": str(uuid.uuid4()), "status": "accepted"}, status=202)

    async def upload_url(request):
        sid = (await request.json()).get("sensor_id", "x")
        k = "images/%s/%s.jpg" % (sid, uuid.uuid4())
        return web.json_response({"object_key": k, "url": "http://%s/upload/%s" % (request.host, k),
                                  "fields": {"key": k}, "expires_in": 600, "max_bytes": 1048576})

    async def upload(request):
        data = await request.post()
        counts["uploaded_images"] += 1
        counts["uploaded_bytes"] += len(data["file"].file.read())
        return web.Response(status=204)

    app = web.Application(middlewares=[auth], client_max_size=2 * 1024 * 1024)
    app.add_routes([web.post("/ingest", ingest), web.post("/upload-url", upload_url),
                    web.post(r"/upload/{key:.*}", upload)])
    return app

async def printer():
    last = collections.Counter()
    while True:
        await asyncio.sleep(1)
        if counts != last:
            logging.info("totals: %s", dict(counts))
            last = collections.Counter(counts)

async def main(port, key):
    runner = web.AppRunner(make_app(key))
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", port).start()
    logging.info("local receiver on :%d", port)
    await printer()

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--key", default="change-me")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    asyncio.run(main(a.port, a.key))

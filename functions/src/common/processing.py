from datetime import datetime

from .validation import parse_ts

RANGES = {
    "temperature": (-60.0, 60.0),
    "humidity": (0.0, 100.0),
    "light": (0.0, 130000.0),
    "camera": (1.0, 1048576.0),
}
MAX_DELTA = {"temperature": 5.0, "humidity": 20.0, "light": 20000.0}

CANONICAL_UNIT = {"temperature": "°C", "humidity": "%", "light": "lx", "camera": "bytes"}

def _temperature(value, unit):
    u = unit.strip().lower()
    if u in ("c", "°c", "celsius"):
        return value
    if u in ("f", "°f", "fahrenheit"):
        return (value - 32.0) * 5.0 / 9.0
    if u in ("k", "kelvin"):
        return value - 273.15
    raise ValueError("unsupported temperature unit: %r" % unit)

def _humidity(value, unit):
    u = unit.strip().lower()
    if u in ("%", "percent"):
        return value
    if u in ("ratio", "fraction"):
        return value * 100.0
    raise ValueError("unsupported humidity unit: %r" % unit)

def _light(value, unit):
    u = unit.strip().lower()
    if u in ("lx", "lux"):
        return value
    if u == "klx":
        return value * 1000.0
    raise ValueError("unsupported light unit: %r" % unit)

def _camera(value, unit):
    if unit.strip().lower() in ("bytes", "b"):
        return value
    raise ValueError("unsupported camera unit: %r" % unit)

NORMALIZERS = {"temperature": _temperature, "humidity": _humidity,
               "light": _light, "camera": _camera}

def process(msg: dict, previous_value, object_size=None) -> dict:
    stype = msg["sensor_type"]
    value = NORMALIZERS[stype](msg["value"], msg["unit"])
    reasons = []

    if stype == "camera":
        value = float(object_size(msg["object_key"]))

    lo, hi = RANGES[stype]
    if not lo <= value <= hi:
        reasons.append("out_of_range")

    delta = None
    if previous_value is not None and stype in MAX_DELTA:
        delta = round(value - previous_value, 4)
        if abs(delta) > MAX_DELTA[stype]:
            reasons.append("spike")

    return {
        "message_id": msg["message_id"],
        "sensor_id": msg["sensor_id"],
        "sensor_type": stype,
        "value": round(value, 4),
        "unit": CANONICAL_UNIT[stype],
        "raw_value": msg["value"],
        "raw_unit": msg["unit"],
        "lat": msg["location"]["lat"],
        "lon": msg["location"]["lon"],
        "measured_at": parse_ts(msg["measured_at"]),
        "received_at": parse_ts(msg["received_at"]) if msg.get("received_at") else datetime.now().astimezone(),
        "delta": delta,
        "is_anomaly": bool(reasons),
        "anomaly_reason": ",".join(reasons) or None,
        "object_key": msg.get("object_key"),
    }

import math
import re
import uuid
from datetime import datetime, timezone

SENSOR_TYPES = ("temperature", "humidity", "light", "camera")
SENSOR_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
MAX_UNIT_LEN = 16
MAX_OBJECT_KEY_LEN = 256

def format_ts(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

def parse_ts(value) -> datetime:
    if not isinstance(value, str):
        raise ValueError("must be an ISO 8601 string")
    try:
        dt = datetime.fromisoformat(value.strip())
    except ValueError:
        raise ValueError("must be an ISO 8601 timestamp, e.g. 2026-12-11T12:00:00Z")
    if dt.tzinfo is None:
        raise ValueError("must contain a timezone (use UTC, e.g. suffix Z)")
    return dt.astimezone(timezone.utc)

def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

def validate_measurement(payload):
    errors = []
    if not isinstance(payload, dict):
        return None, [{"field": "body", "error": "must be a JSON object"}]

    def err(field, msg):
        errors.append({"field": field, "error": msg})

    sensor_id = payload.get("sensor_id")
    if not isinstance(sensor_id, str) or not SENSOR_ID_RE.match(sensor_id):
        err("sensor_id", "required string, 1-64 chars of [A-Za-z0-9_.-]")

    sensor_type = payload.get("sensor_type")
    if sensor_type not in SENSOR_TYPES:
        err("sensor_type", "must be one of: " + ", ".join(SENSOR_TYPES))

    value = payload.get("value")
    if not _is_number(value):
        err("value", "required finite number")

    unit = payload.get("unit")
    if not isinstance(unit, str) or not (1 <= len(unit) <= MAX_UNIT_LEN):
        err("unit", "required string, 1-%d chars" % MAX_UNIT_LEN)

    lat = lon = None
    location = payload.get("location")
    if not isinstance(location, dict):
        err("location", "required object with numeric lat and lon")
    else:
        lat, lon = location.get("lat"), location.get("lon")
        if not _is_number(lat) or not -90 <= lat <= 90:
            err("location.lat", "required number in [-90, 90]")
        if not _is_number(lon) or not -180 <= lon <= 180:
            err("location.lon", "required number in [-180, 180]")

    measured_at = None
    try:
        measured_at = parse_ts(payload.get("measured_at"))
    except ValueError as e:
        err("measured_at", str(e))

    object_key = payload.get("object_key")
    if sensor_type == "camera":
        if (not isinstance(object_key, str) or not object_key
                or len(object_key) > MAX_OBJECT_KEY_LEN
                or (isinstance(sensor_id, str)
                    and not object_key.startswith("images/%s/" % sensor_id))):
            err("object_key", "required for camera: key returned by /upload-url "
                              "(images/<sensor_id>/...)")
    elif object_key is not None:
        err("object_key", "allowed only for sensor_type=camera")

    message_id = payload.get("message_id")
    if message_id is not None:
        try:
            message_id = str(uuid.UUID(str(message_id)))
        except ValueError:
            err("message_id", "must be a UUID")

    if errors:
        return None, errors

    cleaned = {
        "sensor_id": sensor_id,
        "sensor_type": sensor_type,
        "value": float(value),
        "unit": unit,
        "location": {"lat": float(lat), "lon": float(lon)},
        "measured_at": format_ts(measured_at),
    }
    if sensor_type == "camera":
        cleaned["object_key"] = object_key
    if message_id:
        cleaned["message_id"] = message_id
    return cleaned, []

import logging

from common import storage
from common.http import authorized, json_body, response
from common.validation import SENSOR_ID_RE

logger = logging.getLogger()
logger.setLevel(logging.INFO)

def handler(event, context):
    if not authorized(event):
        return response(401, {"error": "unauthorized", "detail": "missing or invalid x-api-key"})
    try:
        payload = json_body(event)
    except ValueError as e:
        return response(400, {"error": "bad_request", "detail": str(e)})

    sensor_id = payload.get("sensor_id") if isinstance(payload, dict) else None
    if not isinstance(sensor_id, str) or not SENSOR_ID_RE.match(sensor_id):
        return response(400, {"error": "validation_failed", "details": [
            {"field": "sensor_id", "error": "required string, 1-64 chars of [A-Za-z0-9_.-]"}]})

    upload = storage.new_upload(sensor_id)
    logger.info("issued upload url key=%s", upload["object_key"])
    return response(200, upload)

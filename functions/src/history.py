import logging

from common import db, dynamo, storage
from common.http import authorized, response
from common.validation import SENSOR_ID_RE, format_ts, parse_ts

logger = logging.getLogger()
logger.setLevel(logging.INFO)

DEFAULT_LIMIT, MAX_LIMIT = 100, 1000

def stats(event):
    db.ensure_schema()
    return response(200, db.stats())

def handler(event, context):
    if not authorized(event):
        return response(401, {"error": "unauthorized", "detail": "missing or invalid x-api-key"})
    if event.get("routeKey") == "GET /stats":
        return stats(event)

    sensor_id = (event.get("pathParameters") or {}).get("sensor_id", "")
    if not SENSOR_ID_RE.match(sensor_id):
        return response(400, {"error": "validation_failed", "details": [
            {"field": "sensor_id", "error": "invalid sensor id"}]})

    q = event.get("queryStringParameters") or {}
    errors, frm, to = [], None, None
    for name in ("from", "to"):
        if q.get(name):
            try:
                dt = parse_ts(q[name].replace(" ", "+"))
                if name == "from":
                    frm = dt
                else:
                    to = dt
            except ValueError as e:
                errors.append({"field": name, "error": str(e)})
    limit = DEFAULT_LIMIT
    if q.get("limit"):
        try:
            limit = int(q["limit"])
            if not 1 <= limit <= MAX_LIMIT:
                raise ValueError
        except ValueError:
            errors.append({"field": "limit", "error": "integer in [1, %d]" % MAX_LIMIT})
    source = q.get("source", "sql")
    if source not in ("sql", "dynamodb"):
        errors.append({"field": "source", "error": "sql or dynamodb"})
    if frm and to and frm > to:
        errors.append({"field": "from", "error": "must be <= to"})
    if errors:
        return response(400, {"error": "validation_failed", "details": errors})

    if source == "sql":
        db.ensure_schema()
        items = db.history(sensor_id, frm, to, limit)
    else:
        items = dynamo.history(sensor_id, format_ts(frm) if frm else None,
                               format_ts(to) if to else None, limit)

    for it in items:
        if it.get("object_key"):
            it["url"] = storage.read_url(it["object_key"])

    return response(200, items, headers={"x-source": source})

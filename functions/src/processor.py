import json
import logging

from common import db, dynamo, processing, storage
from common.validation import validate_measurement

logger = logging.getLogger()
logger.setLevel(logging.INFO)

def handle_record(record):
    try:
        body = json.loads(record["body"])
    except json.JSONDecodeError:
        raise ValueError("message body is not valid JSON")

    msg, errors = validate_measurement(body)
    if errors:
        raise ValueError("invalid message: %s" % json.dumps(errors))
    msg["message_id"] = msg.get("message_id") or record["messageId"]
    received_at = body.get("received_at")
    if received_at:
        msg["received_at"] = received_at

    db.ensure_schema()
    previous = db.previous_value(msg["sensor_id"], msg["measured_at"])
    row = processing.process(msg, previous, object_size=storage.object_size)

    dynamo.put_raw(msg, received_at or row["received_at"].isoformat())
    inserted = db.insert_measurement(row)

    logger.info(json.dumps({
        "event": "processed" if inserted else "duplicate_skipped",
        "message_id": row["message_id"], "sensor_id": row["sensor_id"],
        "type": row["sensor_type"], "value": row["value"], "unit": row["unit"],
        "delta": row["delta"], "anomaly": row["anomaly_reason"],
    }, ensure_ascii=False))

def handler(event, context):
    failures = []
    for record in event["Records"]:
        try:
            handle_record(record)
        except Exception as e:
            logger.error(json.dumps({"event": "failed", "sqs_message_id": record["messageId"],
                                     "receive_count": record.get("attributes", {}).get("ApproximateReceiveCount"),
                                     "error": "%s: %s" % (type(e).__name__, e)}, ensure_ascii=False))
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}

import json
import logging
import os
import uuid
from datetime import datetime, timezone

import boto3

from common.http import authorized, json_body, response
from common.validation import format_ts, validate_measurement

logger = logging.getLogger()
logger.setLevel(logging.INFO)

_sqs = None

def sqs():
    global _sqs
    if _sqs is None:
        _sqs = boto3.client("sqs")
    return _sqs

def handler(event, context):
    if not authorized(event):
        return response(401, {"error": "unauthorized", "detail": "missing or invalid x-api-key"})

    try:
        payload = json_body(event)
    except ValueError as e:
        return response(400, {"error": "bad_request", "detail": str(e)})

    msg, errors = validate_measurement(payload)
    if errors:
        return response(400, {"error": "validation_failed", "details": errors})

    msg["message_id"] = str(uuid.uuid4())
    msg["received_at"] = format_ts(datetime.now(timezone.utc))

    try:
        sqs().send_message(
            QueueUrl=os.environ["QUEUE_URL"],
            MessageBody=json.dumps(msg),
            MessageAttributes={"sensor_type": {"DataType": "String", "StringValue": msg["sensor_type"]}},
        )
    except Exception:
        logger.exception("failed to enqueue")
        return response(503, {"error": "queue_unavailable", "detail": "try again later"})

    return response(202, {"message_id": msg["message_id"], "status": "accepted"})

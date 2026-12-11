import json
import os
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

_table = None

def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["DYNAMODB_TABLE"])
    return _table

def put_raw(msg: dict, received_at: str):
    item = {
        "sensor_id": msg["sensor_id"],
        "measured_at": msg["measured_at"],
        "message_id": msg["message_id"],
        "sensor_type": msg["sensor_type"],
        "value": Decimal(repr(msg["value"])),
        "unit": msg["unit"],
        "lat": Decimal(repr(msg["location"]["lat"])),
        "lon": Decimal(repr(msg["location"]["lon"])),
        "received_at": received_at,
        "raw_body": json.dumps(msg, ensure_ascii=False),
    }
    if msg.get("object_key"):
        item["object_key"] = msg["object_key"]
    table().put_item(Item=item)

def history(sensor_id, frm, to, limit):
    cond = Key("sensor_id").eq(sensor_id)
    if frm and to:
        cond &= Key("measured_at").between(frm, to)
    elif frm:
        cond &= Key("measured_at").gte(frm)
    elif to:
        cond &= Key("measured_at").lte(to)
    resp = table().query(KeyConditionExpression=cond, ScanIndexForward=False, Limit=limit)
    out = []
    for it in resp["Items"]:
        row = {
            "message_id": it["message_id"],
            "sensor_id": it["sensor_id"],
            "sensor_type": it["sensor_type"],
            "value": float(it["value"]),
            "unit": it["unit"],
            "location": {"lat": float(it["lat"]), "lon": float(it["lon"])},
            "measured_at": it["measured_at"],
            "received_at": it["received_at"],
        }
        if it.get("object_key"):
            row["object_key"] = it["object_key"]
        out.append(row)
    return out

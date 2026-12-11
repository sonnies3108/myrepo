import json
import os

import boto3
import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DB_HOST"), reason="TEST_DB_HOST not set")

API_KEY = "test-key"
H = {"x-api-key": API_KEY}

@pytest.fixture()
def env(monkeypatch):
    from moto import mock_aws
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "x")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "x")
    monkeypatch.setenv("AWS_REGION", "eu-central-1")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-central-1")
    monkeypatch.setenv("API_KEY", API_KEY)
    monkeypatch.setenv("DB_HOST", os.environ["TEST_DB_HOST"])
    monkeypatch.setenv("DB_PORT", os.environ.get("TEST_DB_PORT", "5432"))
    monkeypatch.setenv("DB_NAME", "lab3")
    monkeypatch.setenv("DB_USER", "postgres")
    monkeypatch.setenv("DB_PASSWORD", "x")
    monkeypatch.setenv("DB_SSL", "false")
    monkeypatch.setenv("IMAGES_BUCKET", "img-bucket")
    monkeypatch.setenv("DYNAMODB_TABLE", "raw")
    with mock_aws():
        sqs = boto3.client("sqs")
        monkeypatch.setenv("QUEUE_URL", sqs.create_queue(QueueName="q")["QueueUrl"])
        boto3.client("s3").create_bucket(
            Bucket="img-bucket", CreateBucketConfiguration={"LocationConstraint": "eu-central-1"})
        boto3.client("dynamodb").create_table(
            TableName="raw",
            AttributeDefinitions=[{"AttributeName": "sensor_id", "AttributeType": "S"},
                                  {"AttributeName": "measured_at", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "sensor_id", "KeyType": "HASH"},
                       {"AttributeName": "measured_at", "KeyType": "RANGE"}],
            BillingMode="PAY_PER_REQUEST")
        from common import db, dynamo, storage
        db._reset(); db._schema_ready = False
        dynamo._table = None; storage._client = None
        db.execute("DROP TABLE IF EXISTS measurements")
        yield sqs
        db._reset()

def ev(body=None, headers=H, path=None, query=None):
    e = {"headers": headers, "body": json.dumps(body) if body is not None else None}
    if path:
        e["pathParameters"] = {"sensor_id": path}
    e["queryStringParameters"] = query
    return e

def meas(**over):
    m = {"sensor_id": "t1", "sensor_type": "temperature", "value": 20.0, "unit": "°C",
         "location": {"lat": 1.0, "lon": 2.0}, "measured_at": "2026-12-11T12:00:00.000Z"}
    m.update(over)
    return m

def drain(sqs):
    url = os.environ["QUEUE_URL"]
    msgs = sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10, AttributeNames=["All"]).get("Messages", [])
    return [{"messageId": m["MessageId"], "body": m["Body"],
             "attributes": {"ApproximateReceiveCount": "1"}} for m in msgs]

def test_ingest_auth_validation_and_accept(env):
    import ingest
    assert ingest.handler(ev(meas(), headers={}), None)["statusCode"] == 401
    assert ingest.handler(ev(meas(), headers={"x-api-key": "bad"}), None)["statusCode"] == 401
    r = ingest.handler(ev(meas(value="x")), None)
    assert r["statusCode"] == 400 and "value" in r["body"]
    r = ingest.handler(ev(meas()), None)
    assert r["statusCode"] == 202 and json.loads(r["body"])["message_id"]

def test_full_pipeline_idempotency_history(env):
    import history, ingest, processor
    for i, v in enumerate([20.0, 20.5, 31.0]):
        ingest.handler(ev(meas(value=v, measured_at="2026-12-11T12:00:0%d.000Z" % i)), None)
    records = drain(env)
    assert len(records) == 3
    out = processor.handler({"Records": records}, None)
    assert out == {"batchItemFailures": []}
    assert processor.handler({"Records": records}, None) == {"batchItemFailures": []}

    r = history.handler(ev(path="t1", query={"limit": "10"}), None)
    items = json.loads(r["body"])
    assert r["statusCode"] == 200 and len(items) == 3
    assert [i["value"] for i in items] == [31.0, 20.5, 20.0]
    assert items[0]["is_anomaly"] and items[0]["anomaly_reason"] == "spike"
    assert items[0]["delta"] == 10.5 and items[2]["delta"] is None

    r = history.handler(ev(path="t1", query={"from": "2026-12-11T12:00:01Z", "to": "2026-12-11T12:00:01.5Z"}), None)
    assert [i["value"] for i in json.loads(r["body"])] == [20.5]

    r = history.handler(ev(path="t1", query={"source": "dynamodb", "limit": "2"}), None)
    raw = json.loads(r["body"])
    assert len(raw) == 2 and raw[0]["value"] == 31.0 and r["headers"]["x-source"] == "dynamodb"

def test_bad_messages_are_reported_as_batch_failures(env):
    import ingest, processor
    ingest.handler(ev(meas()), None)
    good = drain(env)
    bad = [{"messageId": "bad-1", "body": "not json", "attributes": {}},
           {"messageId": "bad-2", "body": json.dumps(meas(sensor_type="plasma")), "attributes": {}},
           {"messageId": "bad-3", "body": json.dumps(meas(unit="parsec")), "attributes": {}}]
    out = processor.handler({"Records": bad + good}, None)
    assert [f["itemIdentifier"] for f in out["batchItemFailures"]] == ["bad-1", "bad-2", "bad-3"]

def test_camera_flow(env):
    import history, ingest, processor, upload_url
    r = upload_url.handler(ev({"sensor_id": "cam1"}), None)
    up = json.loads(r["body"])
    assert r["statusCode"] == 200 and up["object_key"].startswith("images/cam1/")
    assert any(c == ["content-length-range", 1, 1048576] for c in
               [c for c in json.loads(__import__("base64").b64decode(up["fields"]["policy"]))["conditions"] if isinstance(c, list)])
    boto3.client("s3").put_object(Bucket="img-bucket", Key=up["object_key"], Body=b"x" * 5000)
    ingest.handler(ev(meas(sensor_id="cam1", sensor_type="camera", value=5000, unit="bytes",
                           object_key=up["object_key"])), None)
    processor.handler({"Records": drain(env)}, None)
    items = json.loads(history.handler(ev(path="cam1"), None)["body"])
    assert items[0]["value"] == 5000.0 and items[0]["object_key"] == up["object_key"]
    assert "X-Amz-Signature" in items[0]["url"] and "X-Amz-Expires=900" in items[0]["url"]

def test_camera_without_object_goes_to_failures(env):
    import ingest, processor
    ingest.handler(ev(meas(sensor_id="cam1", sensor_type="camera", value=5, unit="bytes",
                           object_key="images/cam1/missing.jpg")), None)
    out = processor.handler({"Records": drain(env)}, None)
    assert len(out["batchItemFailures"]) == 1

def test_stats_endpoint(env):
    import history, ingest, processor
    ev_stats = ev()
    ev_stats["routeKey"] = "GET /stats"
    assert json.loads(history.handler(ev_stats, None)["body"])["total"] == 0
    ingest.handler(ev(meas()), None)
    ingest.handler(ev(meas(value=99.0, measured_at="2026-12-11T12:00:01.000Z")), None)
    processor.handler({"Records": drain(env)}, None)
    s = json.loads(history.handler(ev_stats, None)["body"])
    assert s["total"] == 2 and s["anomalies"] == 1 and s["sensors"][0]["sensor_id"] == "t1"

def test_history_validation(env):
    import history
    for q in ({"limit": "0"}, {"limit": "abc"}, {"from": "yesterday"}, {"source": "x"},
              {"from": "2026-12-12T00:00:00Z", "to": "2026-12-11T00:00:00Z"}):
        assert history.handler(ev(path="t1", query=q), None)["statusCode"] == 400, q
    assert history.handler(ev(path="../x"), None)["statusCode"] == 400
    assert history.handler(ev(path="t1", headers={}), None)["statusCode"] == 401

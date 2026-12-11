import hmac
import json
import os

def response(status: int, body, headers=None):
    h = {"content-type": "application/json"}
    if headers:
        h.update(headers)
    return {"statusCode": status, "headers": h, "body": json.dumps(body, ensure_ascii=False)}

def authorized(event) -> bool:
    expected = os.environ.get("API_KEY", "")
    provided = (event.get("headers") or {}).get("x-api-key", "")
    if not expected:
        return False
    return hmac.compare_digest(provided.encode(), expected.encode())

def json_body(event):
    import base64
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    if len(raw) > 16 * 1024:
        raise ValueError("body too large")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        raise ValueError("body is not valid JSON")

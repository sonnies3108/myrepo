import os
import uuid

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

MAX_IMAGE_BYTES = 1024 * 1024
UPLOAD_URL_TTL = 600
READ_URL_TTL = 900

_client = None

def s3():
    global _client
    if _client is None:
        _client = boto3.client(
            "s3",
            region_name=os.environ.get("AWS_REGION", "eu-central-1"),
            config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
        )
    return _client

def bucket() -> str:
    return os.environ["IMAGES_BUCKET"]

def new_upload(sensor_id: str):
    key = "images/%s/%s.jpg" % (sensor_id, uuid.uuid4())
    post = s3().generate_presigned_post(
        Bucket=bucket(),
        Key=key,
        Fields={"Content-Type": "image/jpeg"},
        Conditions=[["content-length-range", 1, MAX_IMAGE_BYTES], {"Content-Type": "image/jpeg"}],
        ExpiresIn=UPLOAD_URL_TTL,
    )
    return {"object_key": key, "url": post["url"], "fields": post["fields"],
            "expires_in": UPLOAD_URL_TTL, "max_bytes": MAX_IMAGE_BYTES}

def read_url(object_key: str) -> str:
    return s3().generate_presigned_url(
        "get_object", Params={"Bucket": bucket(), "Key": object_key}, ExpiresIn=READ_URL_TTL)

def object_size(object_key: str) -> int:
    try:
        return int(s3().head_object(Bucket=bucket(), Key=object_key)["ContentLength"])
    except ClientError as e:
        raise ValueError("object %s not found in bucket (%s)" % (object_key, e.response["Error"]["Code"]))

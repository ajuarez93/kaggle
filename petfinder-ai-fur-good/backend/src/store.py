"""Storage access: one DynamoDB single table (PK/SK + GSI1) and one private S3 bucket.

`PAWTRUST_STORE=memory` (tests, scripts/seed_demo.py --memory, `sam local`) swaps both for in-memory stubs with the
same interface, so nothing below this module imports boto3 at import time.
"""
import base64
import json
import os
import threading
import time
from decimal import Decimal
from typing import Any, Dict, List, Optional

TABLE_NAME = os.environ.get("TABLE_NAME", "pawtrust")
UPLOADS_BUCKET = os.environ.get("UPLOADS_BUCKET", "pawtrust-uploads")


def _to_dynamo(obj):
    """JSON-ish python -> DynamoDB-safe (floats become Decimal through a JSON round trip)."""
    return json.loads(json.dumps(obj), parse_float=Decimal)


def _from_dynamo(obj):
    if isinstance(obj, list):
        return [_from_dynamo(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _from_dynamo(v) for k, v in obj.items()}
    if isinstance(obj, Decimal):
        return int(obj) if obj == obj.to_integral_value() else float(obj)
    return obj


class DynamoTable:
    def __init__(self, name=TABLE_NAME):
        import boto3  # provided by the Lambda runtime

        self._t = boto3.resource("dynamodb").Table(name)

    def get(self, pk: str, sk: str) -> Optional[dict]:
        r = self._t.get_item(Key={"PK": pk, "SK": sk})
        return _from_dynamo(r["Item"]) if "Item" in r else None

    def put(self, item: dict) -> None:
        self._t.put_item(Item=_to_dynamo(item))

    def update(self, pk: str, sk: str, fields: dict) -> dict:
        """Set the given top-level attributes; returns the new item."""
        names = {"#f%d" % i: k for i, k in enumerate(fields)}
        values = {":v%d" % i: v for i, v in enumerate(fields.values())}
        expr = "SET " + ", ".join("%s = :v%d" % (n, i) for i, n in enumerate(names))
        r = self._t.update_item(
            Key={"PK": pk, "SK": sk}, UpdateExpression=expr, ExpressionAttributeNames=names,
            ExpressionAttributeValues=_to_dynamo(values), ReturnValues="ALL_NEW",
        )
        return _from_dynamo(r["Attributes"])

    def delete(self, pk: str, sk: str) -> None:
        self._t.delete_item(Key={"PK": pk, "SK": sk})

    def query(self, pk: str, sk_prefix: Optional[str] = None, index: Optional[str] = None,
              newest_first: bool = False, limit: Optional[int] = None) -> List[dict]:
        from boto3.dynamodb.conditions import Key

        hk, rk = ("GSI1PK", "GSI1SK") if index else ("PK", "SK")
        cond = Key(hk).eq(pk)
        if sk_prefix:
            cond = cond & Key(rk).begins_with(sk_prefix)
        kw: Dict[str, Any] = {"KeyConditionExpression": cond, "ScanIndexForward": not newest_first}
        if index:
            kw["IndexName"] = index
        out: List[dict] = []
        while True:
            if limit:
                kw["Limit"] = limit - len(out)
            r = self._t.query(**kw)
            out.extend(_from_dynamo(r.get("Items", [])))
            if "LastEvaluatedKey" not in r or (limit and len(out) >= limit):
                return out
            kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]

    def scan_prefix(self, pk_prefix: str) -> List[dict]:
        """Full scan filtered by PK prefix (admin reset only)."""
        from boto3.dynamodb.conditions import Attr

        out, kw = [], {"FilterExpression": Attr("PK").begins_with(pk_prefix)}
        while True:
            r = self._t.scan(**kw)
            out.extend(_from_dynamo(r.get("Items", [])))
            if "LastEvaluatedKey" not in r:
                return out
            kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]


class MemoryTable:
    def __init__(self):
        self.items: Dict[tuple, dict] = {}
        self._lock = threading.Lock()

    def get(self, pk, sk):
        it = self.items.get((pk, sk))
        return json.loads(json.dumps(it)) if it is not None else None

    def put(self, item):
        with self._lock:
            self.items[(item["PK"], item["SK"])] = json.loads(json.dumps(item))

    def update(self, pk, sk, fields):
        with self._lock:
            it = self.items.setdefault((pk, sk), {"PK": pk, "SK": sk})
            it.update(json.loads(json.dumps(fields)))
            return json.loads(json.dumps(it))

    def delete(self, pk, sk):
        self.items.pop((pk, sk), None)

    def query(self, pk, sk_prefix=None, index=None, newest_first=False, limit=None):
        hk, rk = ("GSI1PK", "GSI1SK") if index else ("PK", "SK")
        rows = [it for it in self.items.values() if it.get(hk) == pk and (not sk_prefix or str(it.get(rk, "")).startswith(sk_prefix))]
        rows.sort(key=lambda it: str(it.get(rk, "")), reverse=newest_first)
        if limit:
            rows = rows[:limit]
        return json.loads(json.dumps(rows))

    def scan_prefix(self, pk_prefix):
        return json.loads(json.dumps([it for it in self.items.values() if it["PK"].startswith(pk_prefix)]))


class S3Bucket:
    def __init__(self, name=UPLOADS_BUCKET):
        import boto3

        self._s3 = boto3.client("s3")
        self.name = name

    def presign_put(self, key: str, content_type: str, expires: int = 300) -> str:
        return self._s3.generate_presigned_url(
            "put_object", Params={"Bucket": self.name, "Key": key, "ContentType": content_type}, ExpiresIn=expires,
        )

    def head(self, key: str) -> Optional[dict]:
        try:
            r = self._s3.head_object(Bucket=self.name, Key=key)
        except self._s3.exceptions.ClientError as e:  # 404 / 403 when missing
            if e.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound", "403"):
                return None
            raise
        return {"size": r["ContentLength"], "contentType": r.get("ContentType", "")}

    def get(self, key: str) -> bytes:
        return self._s3.get_object(Bucket=self.name, Key=key)["Body"].read()

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        self._s3.put_object(Bucket=self.name, Key=key, Body=data, ContentType=content_type)

    def delete(self, key: str) -> None:
        self._s3.delete_object(Bucket=self.name, Key=key)

    def download(self, key: str, path: str) -> None:
        self._s3.download_file(self.name, key, path)

    def exists(self, key: str) -> bool:
        return self.head(key) is not None


class MemoryBucket:
    def __init__(self, name="memory-bucket"):
        self.name = name
        self.objects: Dict[str, dict] = {}

    def presign_put(self, key, content_type, expires=300):
        return "memory://%s/%s?content-type=%s&expires=%d" % (self.name, key, content_type, int(time.time()) + expires)

    def head(self, key):
        o = self.objects.get(key)
        return {"size": len(o["data"]), "contentType": o["contentType"]} if o else None

    def get(self, key):
        return self.objects[key]["data"]

    def put(self, key, data, content_type="application/octet-stream"):
        self.objects[key] = {"data": bytes(data), "contentType": content_type}

    def delete(self, key):
        self.objects.pop(key, None)

    def download(self, key, path):
        with open(path, "wb") as f:
            f.write(self.objects[key]["data"])

    def exists(self, key):
        return key in self.objects


_table = None
_bucket = None


def use_memory() -> bool:
    return os.environ.get("PAWTRUST_STORE", "").lower() == "memory"


def table():
    global _table
    if _table is None:
        _table = MemoryTable() if use_memory() else DynamoTable()
    return _table


def bucket():
    global _bucket
    if _bucket is None:
        _bucket = MemoryBucket() if use_memory() else S3Bucket()
    return _bucket


def reset_for_tests(new_table=None, new_bucket=None):
    """Swap the singletons (tests and the in-memory seed)."""
    global _table, _bucket
    _table, _bucket = new_table, new_bucket


def b64(arr_bytes: bytes) -> str:
    return base64.b64encode(arr_bytes).decode("ascii")


def unb64(s: str) -> bytes:
    return base64.b64decode(s)

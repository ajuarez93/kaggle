"""Offline test setup: in-memory table/bucket, DEMO_MODE on, no AWS, no network.

The pipeline parity test needs the real index files; it reads them from PAWTRUST_V4_DIR / PAWTRUST_V1_DIR (defaults
below) and is skipped with a clear message when they are missing.
"""
import importlib
import importlib.util
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)
SRC = os.path.join(BACKEND, "src")
PROJECT = os.path.dirname(BACKEND)
DEMO_PHOTOS = os.path.join(PROJECT, "app", "public", "demo")

# Kaggle kernel outputs (not committed): point the env vars at them, or symlink them under backend/.index/ (gitignored)
V4_DIR = os.environ.get("PAWTRUST_V4_DIR", os.path.join(BACKEND, ".index", "v4-out"))
V1_DIR = os.environ.get("PAWTRUST_V1_DIR", os.path.join(BACKEND, ".index", "v1-out"))
BUNDLE = os.path.join(BACKEND, ".pytest-bundle")  # symlinks to the six files the Lambda reads from s3://.../index/

os.environ.update({
    "PAWTRUST_STORE": "memory", "DEMO_MODE": "true", "MEDIA_BASE": "https://d123.cloudfront.net/media",
    "SITE_URL": "https://d123.cloudfront.net", "TABLE_NAME": "test", "UPLOADS_BUCKET": "test-bucket", "LIVE_REFRESH_S": "0",
})
os.environ.pop("STRIPE_SECRET_KEY", None)
os.environ.pop("STRIPE_SECRET_PARAM", None)
if SRC not in sys.path:
    sys.path.insert(0, SRC)


def bundle_dir():
    files = {"index_vectors_multicrop_int8.npz": V4_DIR, "index_phash_multicrop.csv": V4_DIR, "pca128.npz": V1_DIR,
             "index_adoption.csv": V1_DIR, "index_pawpularity.csv": V1_DIR, "effb0_features.onnx": V1_DIR}
    if not all(os.path.exists(os.path.join(d, f)) for f, d in files.items()):
        return None
    os.makedirs(BUNDLE, exist_ok=True)
    for f, d in files.items():
        dst = os.path.join(BUNDLE, f)
        if not os.path.lexists(dst):
            os.symlink(os.path.join(d, f), dst)
    return BUNDLE


_bundle = bundle_dir()
if _bundle:
    os.environ["INDEX_LOCAL_DIR"] = _bundle

import store  # noqa: E402

MODULES = ["common", "store", "dupindex", "signals", "auth", "photos", "campaigns", "clinics", "donations", "demo", "app"]


@pytest.fixture()
def fresh():
    """Fresh in-memory store (and reload of the modules that cache module-level state)."""
    store.reset_for_tests(store.MemoryTable(), store.MemoryBucket())
    import dupindex

    dupindex.invalidate_live()
    yield store
    store.reset_for_tests(None, None)


@pytest.fixture()
def api(fresh):
    import app

    def call(method, path, body=None, sub=None, groups=None, route=None, headers=None, raw=None, params=None):
        event = {"routeKey": route or "%s %s" % (method, path), "rawPath": path, "requestContext": {"http": {"method": method}},
                 "headers": headers or {}, "pathParameters": params or {}}
        if sub:
            claims = {"sub": sub, "email": sub + "@example.com"}
            if groups:
                claims["cognito:groups"] = "[" + " ".join(groups) + "]"
            event["requestContext"]["authorizer"] = {"jwt": {"claims": claims}}
        if raw is not None:
            event["body"] = raw
        elif body is not None:
            event["body"] = json.dumps(body)
        r = app.handler(event, None)
        return r["statusCode"], json.loads(r["body"])

    return call


@pytest.fixture()
def seeded(fresh):
    import demo

    demo.reseed(upload_photos=True, photos_dir=DEMO_PHOTOS)
    return fresh


@pytest.fixture(scope="session")
def index_available():
    if not _bundle:
        pytest.skip("index files not found: set PAWTRUST_V4_DIR and PAWTRUST_V1_DIR (see tests/conftest.py)")
    if importlib.util.find_spec("onnxruntime") is None:
        pytest.skip("onnxruntime is not installed in this interpreter")
    return _bundle

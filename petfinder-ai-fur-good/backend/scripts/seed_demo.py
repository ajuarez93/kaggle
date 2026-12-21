#!/usr/bin/env python3
"""Seed the 12 demo campaigns, their photos and ledger.

  python3 scripts/seed_demo.py --memory --photos-dir ../app/public/demo        # dry run against the in-memory store
  TABLE_NAME=... UPLOADS_BUCKET=... AWS_PROFILE=... python3 scripts/seed_demo.py --photos-dir ../app/public/demo

Against AWS it writes to DynamoDB and uploads the photo files to s3://<UPLOADS_BUCKET>/uploads/demo/ (skipping the
ones already there). POST /admin/reset re-runs the table part of this from inside the Lambda.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--memory", action="store_true", help="in-memory store, no AWS calls")
    ap.add_argument("--photos-dir", default=os.path.join(os.path.dirname(os.path.dirname(HERE)), "app", "public", "demo"))
    ap.add_argument("--no-upload", action="store_true", help="table only, do not upload photo files")
    ap.add_argument("--keep", action="store_true", help="do not delete existing campaigns, ledger and demo photos first")
    args = ap.parse_args()
    if args.memory:
        os.environ["PAWTRUST_STORE"] = "memory"
    elif not os.environ.get("TABLE_NAME") or not os.environ.get("UPLOADS_BUCKET"):
        sys.exit("TABLE_NAME and UPLOADS_BUCKET are required (or use --memory)")
    if not os.environ.get("MEDIA_BASE") and not args.memory:
        sys.exit("MEDIA_BASE is required (https://<CloudFrontDomain>/media): photo URLs are stored absolute")
    os.environ.setdefault("MEDIA_BASE", "https://example.cloudfront.net/media")  # --memory only
    os.environ.setdefault("DEMO_MODE", "true")

    import demo

    stats = demo.reseed(upload_photos=not args.no_upload, photos_dir=args.photos_dir, clear_first=not args.keep)
    print("seeded " + " ".join("%s=%s" % (k, v) for k, v in stats.items()))
    if args.memory:
        import campaigns

        statuses = {c["id"]: c["trust"]["status"] for c in campaigns.list_campaigns()}
        print(json.dumps(statuses))


if __name__ == "__main__":
    main()

"""Real pipeline parity: actual index files, actual ONNX model, demo photos from app/public/demo.

Each demo photo is a competition-dataset photo, so it must match its own index row (cosine >= 0.99, Hamming 0); a 60%
centre crop re-saved as JPEG q40 must still match (v4 recall 0.998); a synthetic non-animal image must not match.
Then the full flow through the API: upload-url -> (put bytes) -> analyze -> campaign -> live index.
"""
import io
import os
import time

import numpy as np
import pytest
from PIL import Image

from conftest import DEMO_PHOTOS

DEMO = ["21f4a6abf-1.jpg", "dde9d290a-2.jpg", "c32ecd5bf-3.jpg"]
REPORT = {}


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


def test_preprocess_matches_torchvision_rules():
    import signals

    assert signals.resized_size(640, 480) == (341, 256) and signals.resized_size(300, 400) == (256, 341)
    x = signals.preprocess(Image.new("RGB", (640, 480), (124, 116, 104)))
    assert x.shape == (1, 3, 224, 224) and x.dtype == np.float32
    assert np.allclose(x[0, :, 0, 0], ((np.array([124, 116, 104]) / 255 - signals.MEAN[:, 0, 0]) / signals.STD[:, 0, 0]), atol=1e-5)


def test_phash_matches_scipy_recipe():
    """numpy matrix DCT == scipy.fft.dct(norm='ortho') on both axes (when scipy is available), bit rule as in v2/v4."""
    import signals

    rng = np.random.default_rng(1)
    g = rng.random((32, 32)) * 255
    d_np = signals._DCT @ g @ signals._DCT.T
    try:
        from scipy.fft import dct

        d_sp = dct(dct(g, axis=0, norm="ortho"), axis=1, norm="ortho")[:8, :8]
        assert np.allclose(d_np, d_sp, atol=1e-8)
    except ImportError:
        pass
    img = Image.fromarray(rng.integers(0, 255, (100, 120, 3), dtype=np.uint8))
    bits = signals.phash_bits(img)
    assert len(bits) == 64 and bits.count("1") in (31, 32, 33)  # median split of 63 AC terms + DC bit


@pytest.mark.usefixtures("index_available")
def test_demo_photos_match_their_own_index_row(fresh):
    import dupindex
    import signals

    ds = dupindex.dataset()
    assert ds.n == 68223 and ds.M.shape == (7 * ds.n, 128) and ds.H.shape == (3 * ds.n, 8)
    signals.analyze_image(_bytes(os.path.join(DEMO_PHOTOS, DEMO[0])))  # warm-up (session + index)
    rows = []
    for f in DEMO:
        t0 = time.time()
        a = signals.analyze_image(_bytes(os.path.join(DEMO_PHOTOS, f)))
        ms = (time.time() - t0) * 1000
        d = a["duplicate"]
        rows.append((f, d["cosine"], d["hamming"], d["fused"], ms, a["coach"], a["p_cat"]))
        assert d["matched"] is True and d["source"] == {"kind": "dataset", "ref": f, "campaignId": None}
        assert d["cosine"] >= 0.99 and d["hamming"] == 0
        assert set(a["vectors"]) == {"full", "c80", "c60"} and set(a["hashes"]) == {"full", "c80", "c60"}
    REPORT["self"] = rows
    REPORT["analyze_ms"] = float(np.median([r[4] for r in rows]))


@pytest.mark.usefixtures("index_available")
def test_crop60_jpeg40_still_matches_and_noise_does_not(fresh):
    import dupindex
    import signals

    src = DEMO[1]
    img = signals.open_image(_bytes(os.path.join(DEMO_PHOTOS, src)))
    buf = io.BytesIO()
    signals.crop(img, "c60").save(buf, "JPEG", quality=40)
    a = signals.analyze_image(buf.getvalue())
    d = a["duplicate"]
    REPORT["crop60jpeg40"] = (d["cosine"], d["hamming"], d["fused"])
    assert d["matched"] is True and d["source"]["ref"] == src and d["fused"] > dupindex.FUSION_THRESHOLD

    rng = np.random.default_rng(0)
    noise = Image.fromarray(rng.integers(0, 255, (480, 640, 3), dtype=np.uint8))
    buf = io.BytesIO()
    noise.save(buf, "PNG")
    dn = signals.analyze_image(buf.getvalue())["duplicate"]
    g = np.linspace(0, 255, 640).astype(np.uint8)
    grad = Image.fromarray(np.stack([np.tile(g, (480, 1))] * 3, -1))
    buf = io.BytesIO()
    grad.save(buf, "JPEG")
    dg = signals.analyze_image(buf.getvalue())["duplicate"]
    REPORT["noise"] = (dn["cosine"], dn["hamming"], dn["fused"])
    REPORT["gradient"] = (dg["cosine"], dg["hamming"], dg["fused"])
    assert dn["matched"] is False and dn["source"] is None and dn["fused"] <= dupindex.FUSION_THRESHOLD
    assert dg["matched"] is False and dg["fused"] <= dupindex.FUSION_THRESHOLD


@pytest.mark.usefixtures("index_available")
def test_full_flow_upload_analyze_campaign_live_index(api, fresh):
    """A fresh (non-dataset) photo: upload, analyze, publish; the same bytes uploaded again match the live index."""
    import dupindex
    import signals

    base = signals.open_image(_bytes(os.path.join(DEMO_PHOTOS, DEMO[2])))
    # make it a photo the dataset index does not contain: rotated 90 degrees (no indexed crop has that geometry;
    # the v4 index covers full, centre and corner crops, mirror, colour and JPEG edits)
    fresh_img = base.transpose(Image.ROTATE_90)
    buf = io.BytesIO()
    fresh_img.save(buf, "JPEG", quality=85)
    data = buf.getvalue()

    s, up = api("POST", "/photos/upload-url", body={"contentType": "image/jpeg", "bytes": len(data)}, sub="u1")
    assert s == 201
    fresh.bucket().put(up["key"], data, "image/jpeg")
    s, an = api("POST", "/photos/analyze", body={"photoId": up["photoId"]}, sub="u1")
    assert s == 200 and set(an) == {"photoId", "url", "width", "height", "coach", "p_cat", "species", "duplicate"}
    assert an["url"] == "https://d123.cloudfront.net/media/" + up["key"] and an["species"] in ("cat", "dog")
    if an["duplicate"]["matched"]:
        pytest.skip("edited photo still matched the dataset (fused %.3f); live-index test needs an unmatched photo" % an["duplicate"]["fused"])

    body = {"name": "Milo junior", "species": "dog", "location": "Puchong", "description": "Found near the market, needs a check-up and vaccines.",
            "items": [{"name": "Consultation", "procedure": "consultation", "amount_myr": 60}], "clinicId": "VC-100", "photoIds": [up["photoId"]], "cover": up["photoId"]}
    s, c = api("POST", "/campaigns", body=body, sub="u1")
    assert s == 201 and c["trust"]["status"] == "verified", c["trust"]  # new account only limits; clinic VC-100 is verified
    assert c["photos"][0]["matched"] is None and c["photos"][0]["photoId"] == up["photoId"]

    # second copy of the same bytes, same user: blocked as a reused photo through the live index
    s, up2 = api("POST", "/photos/upload-url", body={"contentType": "image/jpeg", "bytes": len(data)}, sub="u1")
    fresh.bucket().put(up2["key"], data, "image/jpeg")
    dupindex.invalidate_live()
    s, an2 = api("POST", "/photos/analyze", body={"photoId": up2["photoId"]}, sub="u1")
    assert an2["duplicate"]["matched"] is True and an2["duplicate"]["source"] == {"kind": "campaign", "ref": up["photoId"], "campaignId": c["id"]}
    REPORT["live"] = (an2["duplicate"]["cosine"], an2["duplicate"]["hamming"], an2["duplicate"]["fused"])
    # a second active campaign from a new account is refused by the limits before anything is written
    s, err = api("POST", "/campaigns", body=dict(body, photoIds=[up2["photoId"]], cover=up2["photoId"]), sub="u1")
    assert s == 422 and err["error"] == "new_account_limit"
    api("PATCH", "/me", body={"accountAgeDays": 400}, sub="u1")
    s, c2 = api("POST", "/campaigns", body=dict(body, photoIds=[up2["photoId"]], cover=up2["photoId"]), sub="u1")
    assert s == 201 and c2["trust"]["status"] == "blocked" and c2["trust"]["rules"]["reused_photo"]["fired"]
    assert c2["id"] not in [x["id"] for x in api("GET", "/campaigns")[1]], "blocked user campaigns are never listed"
    assert api("GET", "/campaigns/" + c2["id"], route="GET /campaigns/{id}", params={"id": c2["id"]})[0] == 404


def test_zz_report(request):
    if REPORT:
        print("\nPARITY REPORT")
        for r in REPORT.get("self", []):
            print("  %s cosine=%.4f hamming=%d fused=%.4f analyze=%.0f ms coach=%.2f p_cat=%.5f" % r)
        for k in ("crop60jpeg40", "noise", "gradient", "live"):
            if k in REPORT:
                print("  %s cosine=%.4f hamming=%s fused=%.4f" % (k, REPORT[k][0], REPORT[k][1], REPORT[k][2]))
        print("  analyze median ms (3 ONNX runs + search, this machine): %.0f" % REPORT.get("analyze_ms", 0))

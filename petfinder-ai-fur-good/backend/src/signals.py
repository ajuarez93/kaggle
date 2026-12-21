"""Server-side signals. The browser values are never trusted; everything is recomputed from the S3 object.

Image: EfficientNet-B0 fp32 ONNX (onnxruntime CPU), preprocessing identical to app/src/lib/preprocess.js and to the
notebooks (torchvision transforms: resize short side 256 bilinear, centre crop 224, ImageNet mean/std) -> 1280-d.
Heads: coach (ridge) and species (logistic regression) from artifacts/*.json, same linear maths as app/src/lib/heads.js.
pHash: grey (PIL 'L'), 32x32 LANCZOS, orthonormal 2-D DCT (numpy matrix form of scipy.fft.dct norm='ortho'),
top-left 8x8, bit = coefficient > median of the 63 AC terms.
Text and cost: `score_text_compact` and `cost_check` from trust_rules.py (copied by sync_artifacts.sh).
"""
import io
import json
import math
import os
import threading
import time
from typing import Dict, List, Optional

import numpy as np
from PIL import Image, ImageOps

import dupindex
import trust_rules

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.join(HERE, "artifacts")
MODEL_FILE = "effb0_features.onnx"
MODEL_CACHE = os.path.join(dupindex.INDEX_CACHE_DIR, MODEL_FILE)
# crops of the uploaded image stored for the live index (each needs one ONNX run); the dataset index has all 7
LIVE_INDEX_CROPS = [c for c in os.environ.get("LIVE_INDEX_CROPS", "full,c80,c60").split(",") if c]

RESIZE, CROP = 256, 224
MEAN = np.array([0.485, 0.456, 0.406], np.float32).reshape(3, 1, 1)
STD = np.array([0.229, 0.224, 0.225], np.float32).reshape(3, 1, 1)
CROP_BOXES = {"c80": (0.1, 0.1, 0.9, 0.9), "c60": (0.2, 0.2, 0.8, 0.8), "tl": (0, 0, 0.8, 0.8), "tr": (0.2, 0, 1, 0.8), "bl": (0, 0.2, 0.8, 1), "br": (0.2, 0.2, 1, 1)}


def _load_json(name):
    with open(os.path.join(ART, name)) as f:
        return json.load(f)


COACH = _load_json("coach_ridge.json")
SPECIES = _load_json("species_logreg.json")
TEXT_COMPACT = _load_json("text_anomaly_compact.json")
PRICE_REFERENCE = _load_json("vet_price_reference.json")
for _h in (COACH, SPECIES):
    for _k in ("mean", "scale", "coef"):
        _h[_k] = np.asarray(_h[_k], np.float32)


# ----------------------------------------------------------------------------------------------- image pipeline
def open_image(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img)  # phones store the rotation in EXIF; browsers apply it, PIL does not
    return img.convert("RGB")


def crop(img: Image.Image, name: str) -> Image.Image:
    if name == "full":
        return img
    w, h = img.size
    b = CROP_BOXES[name]
    return img.crop((int(w * b[0]), int(h * b[1]), int(w * b[2]), int(h * b[3])))


def resized_size(w: int, h: int):
    """torchvision F.resize rule for size=[256]."""
    short, long = (w, h) if w <= h else (h, w)
    new_long = int(RESIZE * long / short)
    return (RESIZE, new_long) if w <= h else (new_long, RESIZE)


def preprocess(img: Image.Image) -> np.ndarray:
    """RGB PIL image -> float32 (1, 3, 224, 224), torchvision ImageClassification semantics."""
    ow, oh = resized_size(*img.size)
    r = img.resize((ow, oh), Image.BILINEAR)
    top = int(round((oh - CROP) / 2.0))
    left = int(round((ow - CROP) / 2.0))
    r = r.crop((left, top, left + CROP, top + CROP))
    x = np.asarray(r, np.float32).transpose(2, 0, 1) / 255.0
    return ((x - MEAN) / STD)[None].astype(np.float32)


_session = None
_session_lock = threading.Lock()


def _model_path() -> str:
    if dupindex.INDEX_LOCAL_DIR:
        return os.path.join(dupindex.INDEX_LOCAL_DIR, MODEL_FILE)
    if not os.path.exists(MODEL_CACHE):
        from store import bucket

        os.makedirs(dupindex.INDEX_CACHE_DIR, exist_ok=True)
        bucket().download(dupindex.INDEX_PREFIX + MODEL_FILE, MODEL_CACHE)
    return MODEL_CACHE


def session():
    global _session
    with _session_lock:
        if _session is None:
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.intra_op_num_threads = int(os.environ.get("ORT_THREADS", "2"))
            _session = ort.InferenceSession(_model_path(), opts, providers=["CPUExecutionProvider"])
        return _session


def embed(img: Image.Image) -> np.ndarray:
    s = session()
    out = s.run(None, {s.get_inputs()[0].name: preprocess(img)})[0]
    return out[0].astype(np.float32)


def linear_head(e: np.ndarray, head: dict) -> float:
    return float(((e - head["mean"]) / head["scale"]) @ head["coef"] + head["intercept"])


def coach_score(e: np.ndarray) -> float:
    return linear_head(e, COACH)


def species_p_cat(e: np.ndarray) -> float:
    return 1.0 / (1.0 + math.exp(-linear_head(e, SPECIES)))


_N, _K = 32, 8
_DCT = np.array([[math.cos(math.pi * (2 * i + 1) * k / (2 * _N)) * math.sqrt(2.0 / _N) * (math.sqrt(0.5) if k == 0 else 1.0)
                  for i in range(_N)] for k in range(_K)], np.float64)


def phash_bits(img: Image.Image) -> str:
    g = np.asarray(img.convert("L").resize((_N, _N), Image.LANCZOS), np.float32).astype(np.float64)
    d = (_DCT @ g @ _DCT.T).flatten()  # orthonormal DCT-II on both axes, top-left 8x8
    med = np.median(d[1:])
    return "".join("1" if v > med else "0" for v in d)


def phash_bytes(img: Image.Image) -> bytes:
    return dupindex.bits_to_bytes(phash_bits(img))


def mirror(img: Image.Image) -> Image.Image:
    return img.transpose(Image.FLIP_LEFT_RIGHT)


def analyze_image(data: bytes, photo_id: Optional[str] = None) -> dict:
    """Everything the server derives from one uploaded image."""
    t0 = time.time()
    img = open_image(data)
    e_full = embed(img)
    q_vec = dupindex.to_vec(e_full, dupindex.dataset().pca)
    q_hashes = [phash_bytes(img), phash_bytes(mirror(img))]
    dup = dupindex.search(q_vec, q_hashes, exclude_photo_id=photo_id)
    vectors: Dict[str, str] = {}
    hashes: Dict[str, str] = {}
    from store import b64

    for name in LIVE_INDEX_CROPS:
        c = crop(img, name)
        e = e_full if name == "full" else embed(c)
        vectors[name] = b64(dupindex.to_vec(e, dupindex.dataset().pca).tobytes())
        if name in dupindex.PHASH_INDEX:
            hashes[name] = dupindex.bytes_to_hex(q_hashes[0] if name == "full" else phash_bytes(c))
    p_cat = species_p_cat(e_full)
    return {
        "width": img.size[0],
        "height": img.size[1],
        "coach": round(coach_score(e_full), 2),
        "p_cat": round(p_cat, 5),
        "species": "cat" if p_cat >= 0.5 else "dog",
        "duplicate": dup,
        "vectors": vectors,
        "hashes": hashes,
        "ms": int((time.time() - t0) * 1000),
    }


# ----------------------------------------------------------------------------------------------- campaign signals
def text_score(text: str) -> float:
    return float(trust_rules.score_text_compact(text or "", TEXT_COMPACT))


def cost_check(items: List[dict], species: str) -> List[dict]:
    return trust_rules.cost_check(items, species, PRICE_REFERENCE)


def procedures() -> List[dict]:
    return [dict(key=k, **{f: p.get(f) for f in ("label", "species", "low", "high", "unit")}) for k, p in PRICE_REFERENCE["procedures"].items()]


def mean_p_cat(photos: List[dict]) -> Optional[float]:
    ps = [p["p_cat"] for p in photos if p.get("p_cat") is not None]
    return sum(ps) / len(ps) if ps else None


def effective_hamming(photo: dict) -> Optional[int]:
    """What the reused-photo rule sees. The v4 operating point is `fused > threshold`, so a matched photo must fire the
    rule (Hamming <= PHASH_MAX_HAMMING) even when the match came from the embedding, and a photo that is not matched
    must not fire it even if its raw Hamming happens to be small."""
    if photo.get("matched"):
        ham = photo.get("hamming")
        return min(int(ham), trust_rules.PHASH_MAX_HAMMING) if ham is not None else trust_rules.PHASH_MAX_HAMMING
    return None


def build_signals(campaign: dict, clinic: Optional[dict], description: Optional[str] = None) -> dict:
    photos = campaign.get("photos") or []
    return {
        "photos": [{"file": p.get("photoId") or p.get("file"), "hamming": effective_hamming(p), "hamming_raw": p.get("hamming"),
                    "matched": p.get("matched") or None, "cosine": p.get("cosine"), "fused": p.get("fused")} for p in photos],
        "species": {"p_cat": mean_p_cat(photos), "simulated": False},
        "text_score": round(text_score(description if description is not None else campaign.get("description", "")), 6),
        "text_chars": len((campaign.get("description") or "").strip()),
        "cost": cost_check(campaign.get("items") or [], campaign.get("species")),
        "clinic_verified": bool(clinic and clinic.get("verified")),
    }


def _split_reasons(result: dict, signals: dict) -> Dict[str, Optional[str]]:
    """trust_rules appends its reasons in RULES order (cost may add one per item); map them back per rule."""
    reasons = list(result["reasons"])
    out: Dict[str, Optional[str]] = {}
    n_cost = len([c for c in signals.get("cost") or [] if c["status"] == "above_range"])
    for rule in trust_rules.RULES:
        if not result["rules"][rule]:
            out[rule] = None
            continue
        if rule == "cost_out_of_range":
            out[rule] = " ".join(reasons[:n_cost])
            del reasons[:n_cost]
        else:
            out[rule] = reasons.pop(0) if reasons else None
    return out


def evaluate(campaign: dict, clinic: Optional[dict]) -> dict:
    """Campaign (server photo analyses inside) -> API `trust` object."""
    signals = build_signals(campaign, clinic)
    scenario = {"species_declared": campaign["species"], "account_age_days": int(campaign.get("accountAgeDays") or 0)}
    result = trust_rules.trust_status(scenario, signals)
    details = _split_reasons(result, signals)
    return {
        "status": result["status"],
        "rules": {r: {"fired": bool(result["rules"][r]), "detail": details[r]} for r in trust_rules.RULES},
        "signals": signals,
        "payoutBlocked": bool(result["payout_blocked"]),
        "limits": result["limits"],
        "reasons": result["reasons"],
    }

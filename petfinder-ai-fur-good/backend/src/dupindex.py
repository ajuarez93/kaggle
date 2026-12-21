"""Reused-photo index, exactly the v4 operating point (artifacts/dup_thresholds_v4.json).

Dataset index (read-only, loaded once per Lambda container):
  index_vectors_multicrop_int8.npz   keys full, c80, c60, tl, tr, bl, br; int8 N x 128 (PCA-128 of the EfficientNet-B0
                                     embedding, L2-normalised, x127)
  index_phash_multicrop.csv          columns full, c80, c60; 64-char bit strings, same row order
  pca128.npz                         components (128 x 1280), mean (1280)
  index_adoption.csv + index_pawpularity.csv   row order of the index (adoption first), column `file`
Live index: PHOTO# items with published=true (vectors + hashes of the uploaded image), refreshed when older than 60 s.

Query = full image only. cosine = unit(int8 query) . unit(int8 row); Hamming = min over the three stored hashes and the
query as uploaded and mirrored; fused = cosine + weight * max(0, 1 - min(ham, 16) / 16); matched when fused > threshold.
"""
import csv
import io
import json
import os
import threading
import time
from typing import Dict, List, Optional, Tuple

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX_PREFIX = os.environ.get("INDEX_PREFIX", "index/")
INDEX_LOCAL_DIR = os.environ.get("INDEX_LOCAL_DIR")  # tests / local runs: read the files from this directory
INDEX_CACHE_DIR = os.environ.get("INDEX_CACHE_DIR", "/tmp/pawtrust-index")
LIVE_REFRESH_S = int(os.environ.get("LIVE_REFRESH_S", "60"))

with open(os.path.join(HERE, "artifacts", "dup_thresholds_v4.json")) as _f:
    THRESHOLDS = json.load(_f)
INDEX_CROPS: List[str] = THRESHOLDS["index_crops"]
PHASH_INDEX: List[str] = THRESHOLDS["phash_index"]
FUSION_THRESHOLD: float = THRESHOLDS["fusion"]["threshold"]
FUSION_WEIGHT: float = THRESHOLDS["fusion"]["weight"]
PHASH_MAX_HAMMING: int = THRESHOLDS["phash_max_hamming"]

FILES = ["index_vectors_multicrop_int8.npz", "index_phash_multicrop.csv", "pca128.npz", "index_adoption.csv", "index_pawpularity.csv"]
_POPCOUNT = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


# ----------------------------------------------------------------------------------------------- maths
def to_vec(embedding: np.ndarray, pca: dict) -> np.ndarray:
    """1280-d float embedding -> int8 PCA-128 unit vector (v4 to_vec)."""
    z = (np.asarray(embedding, np.float32).reshape(1, -1) - pca["mean"]) @ pca["components"].T
    z = z / (np.linalg.norm(z, axis=1, keepdims=True) + 1e-8)
    return np.clip(np.round(z * 127), -127, 127).astype(np.int8)[0]


def unit(q: np.ndarray) -> np.ndarray:
    q = np.asarray(q, np.float32)
    return q / (np.linalg.norm(q) + 1e-8)


def bits_to_bytes(bits: str) -> bytes:
    return int(bits, 2).to_bytes(8, "big")


def bytes_to_hex(b: bytes) -> str:
    return b.hex()


def hex_to_bytes(h: str) -> bytes:
    return bytes.fromhex(h)


def hamming_bytes(a: bytes, b: bytes) -> int:
    return int(_POPCOUNT[np.frombuffer(a, np.uint8) ^ np.frombuffer(b, np.uint8)].sum())


def fuse(cosine: float, hamming: Optional[int]) -> float:
    ham = 16 if hamming is None else min(int(hamming), 16)
    return float(cosine) + FUSION_WEIGHT * max(0.0, 1.0 - ham / 16.0)


# ----------------------------------------------------------------------------------------------- dataset index
class DatasetIndex:
    def __init__(self, vectors: Dict[str, np.ndarray], hashes: Dict[str, np.ndarray], files: List[str], pca: dict):
        self.n = len(files)
        self.files = files
        self.pca = pca
        # one stacked int8 matrix (crops x N) with per-row norms; cosine = (q_unit . row) / |row|
        self.crops = [c for c in INDEX_CROPS if c in vectors]
        self.M = np.vstack([vectors[c] for c in self.crops])  # int8 (crops*N, 128)
        self.norms = np.sqrt((self.M.astype(np.float32) ** 2).sum(1)) + 1e-8
        self.hash_names = [h for h in PHASH_INDEX if h in hashes]
        self.H = np.vstack([hashes[h] for h in self.hash_names])  # uint8 (hashes*N, 8)
        self.hash_valid = np.vstack([hashes[h + "_valid"] for h in self.hash_names]).reshape(-1)

    def nearest_cosine(self, q_int8: np.ndarray, chunk: int = 16384) -> Tuple[float, int]:
        q = unit(q_int8)
        best, arg = -2.0, 0
        for s in range(0, self.M.shape[0], chunk):
            sc = (self.M[s:s + chunk].astype(np.float32) @ q) / self.norms[s:s + chunk]
            k = int(sc.argmax())
            if sc[k] > best:
                best, arg = float(sc[k]), s + k
        return best, arg % self.n

    def nearest_hamming(self, q_hashes: List[bytes]) -> Tuple[int, int]:
        best, arg = 99, 0
        for qh in q_hashes:
            d = _POPCOUNT[self.H ^ np.frombuffer(qh, np.uint8)].sum(1).astype(np.int16)
            d[~self.hash_valid] = 99
            k = int(d.argmin())
            if d[k] < best:
                best, arg = int(d[k]), k % self.n
        return best, arg


def _parse_hash_csv(text: str) -> Dict[str, np.ndarray]:
    rows = list(csv.reader(io.StringIO(text)))
    header, body = rows[0], rows[1:]
    out = {}
    for ci, name in enumerate(header):
        packed = np.zeros((len(body), 8), np.uint8)
        valid = np.zeros(len(body), bool)
        for i, r in enumerate(body):
            s = r[ci] if ci < len(r) else ""
            if len(s) == 64:
                packed[i] = np.frombuffer(bits_to_bytes(s), np.uint8)
                valid[i] = True
        out[name] = packed
        out[name + "_valid"] = valid
    return out


def _read_files_column(path: str) -> List[str]:
    with open(path, newline="") as f:
        r = csv.DictReader(f)
        return [row["file"] for row in r]


def load_dataset_index(local_dir: str) -> DatasetIndex:
    npz = np.load(os.path.join(local_dir, "index_vectors_multicrop_int8.npz"))
    vectors = {k: npz[k] for k in npz.files}
    with open(os.path.join(local_dir, "index_phash_multicrop.csv")) as f:
        hashes = _parse_hash_csv(f.read())
    pz = np.load(os.path.join(local_dir, "pca128.npz"))
    pca = {"components": pz["components"].astype(np.float32), "mean": pz["mean"].astype(np.float32)}
    files = _read_files_column(os.path.join(local_dir, "index_adoption.csv")) + _read_files_column(os.path.join(local_dir, "index_pawpularity.csv"))
    idx = DatasetIndex(vectors, hashes, files, pca)
    if idx.n != vectors["full"].shape[0]:
        raise RuntimeError("index CSVs (%d rows) do not match the vectors (%d)" % (idx.n, vectors["full"].shape[0]))
    return idx


def _ensure_local_bundle() -> str:
    """Returns a directory with the index files: INDEX_LOCAL_DIR, else downloaded from S3 `index/` into /tmp."""
    if INDEX_LOCAL_DIR:
        return INDEX_LOCAL_DIR
    from store import bucket

    os.makedirs(INDEX_CACHE_DIR, exist_ok=True)
    b = bucket()
    for name in FILES:
        dst = os.path.join(INDEX_CACHE_DIR, name)
        if not os.path.exists(dst):
            b.download(INDEX_PREFIX + name, dst)
    return INDEX_CACHE_DIR


# ----------------------------------------------------------------------------------------------- live index
class LiveIndex:
    """Vectors and hashes of published campaign photos (PHOTO# items with published=true)."""

    def __init__(self):
        self.loaded_at = 0.0
        self.photo_ids: List[str] = []
        self.campaign_ids: List[str] = []
        self.M = np.zeros((0, 128), np.float32)   # unit vectors, one row per stored crop vector
        self.M_row_photo = np.zeros(0, np.int64)   # row -> photo index
        self.H = np.zeros((0, 8), np.uint8)
        self.H_row_photo = np.zeros(0, np.int64)

    def rebuild(self, items: List[dict]) -> None:
        from store import unb64

        pids, cids, vec_rows, vec_owner, h_rows, h_owner = [], [], [], [], [], []
        for it in items:
            vectors = it.get("vectors") or {}
            hashes = it.get("hashes") or {}
            if not vectors:
                continue
            k = len(pids)
            pids.append(it["photoId"])
            cids.append(it.get("campaignId"))
            for v in vectors.values():
                vec_rows.append(unit(np.frombuffer(unb64(v), np.int8)))
                vec_owner.append(k)
            for h in hashes.values():
                h_rows.append(np.frombuffer(hex_to_bytes(h), np.uint8))
                h_owner.append(k)
        self.photo_ids, self.campaign_ids = pids, cids
        self.M = np.vstack(vec_rows) if vec_rows else np.zeros((0, 128), np.float32)
        self.M_row_photo = np.array(vec_owner, np.int64)
        self.H = np.vstack(h_rows) if h_rows else np.zeros((0, 8), np.uint8)
        self.H_row_photo = np.array(h_owner, np.int64)
        self.loaded_at = time.time()

    def nearest_cosine(self, q_int8: np.ndarray, exclude_photo_id: Optional[str] = None) -> Tuple[float, Optional[int]]:
        if self.M.shape[0] == 0:
            return -2.0, None
        sc = self.M @ unit(q_int8)
        if exclude_photo_id in self.photo_ids:
            sc[self.M_row_photo == self.photo_ids.index(exclude_photo_id)] = -2.0
        k = int(sc.argmax())
        return float(sc[k]), int(self.M_row_photo[k])

    def nearest_hamming(self, q_hashes: List[bytes], exclude_photo_id: Optional[str] = None) -> Tuple[int, Optional[int]]:
        if self.H.shape[0] == 0:
            return 99, None
        best, arg = 99, None
        for qh in q_hashes:
            d = _POPCOUNT[self.H ^ np.frombuffer(qh, np.uint8)].sum(1).astype(np.int16)
            if exclude_photo_id in self.photo_ids:
                d[self.H_row_photo == self.photo_ids.index(exclude_photo_id)] = 99
            k = int(d.argmin())
            if d[k] < best:
                best, arg = int(d[k]), int(self.H_row_photo[k])
        return best, arg


def published_photo_items() -> List[dict]:
    from store import table

    return table().query("PHOTOS", index="GSI1")


# ----------------------------------------------------------------------------------------------- singleton + search
_lock = threading.Lock()
_dataset: Optional[DatasetIndex] = None
_live = LiveIndex()


def dataset() -> DatasetIndex:
    global _dataset
    with _lock:
        if _dataset is None:
            _dataset = load_dataset_index(_ensure_local_bundle())
        return _dataset


def live(force: bool = False) -> LiveIndex:
    with _lock:
        if force or time.time() - _live.loaded_at > LIVE_REFRESH_S:
            _live.rebuild(published_photo_items())
        return _live


def invalidate_live() -> None:
    _live.loaded_at = 0.0


def search(q_int8: np.ndarray, q_hashes: List[bytes], exclude_photo_id: Optional[str] = None) -> dict:
    """Nearest photo over the dataset index and the live index; returns the API `duplicate` object."""
    ds = dataset()
    cos_d, row_d = ds.nearest_cosine(q_int8)
    ham_d, hrow_d = ds.nearest_hamming(q_hashes)
    lv = live()
    cos_l, row_l = lv.nearest_cosine(q_int8, exclude_photo_id)
    ham_l, hrow_l = lv.nearest_hamming(q_hashes, exclude_photo_id)

    # the fused score takes the best cosine and the best Hamming wherever they come from (as in the v4 evaluation)
    cosine, hamming = max(cos_d, cos_l), min(ham_d, ham_l)
    fused = fuse(cosine, hamming if hamming < 99 else None)
    matched = fused > FUSION_THRESHOLD

    # the source is the photo the strongest signal points to: pHash wins when it is within the calibrated distance
    if hamming <= PHASH_MAX_HAMMING:
        from_live = ham_l <= ham_d and hrow_l is not None
        src_row = hrow_l if from_live else hrow_d
    else:
        from_live = cos_l >= cos_d and row_l is not None
        src_row = row_l if from_live else row_d
    if from_live:
        source = {"kind": "campaign", "ref": lv.photo_ids[src_row], "campaignId": lv.campaign_ids[src_row]}
    else:
        source = {"kind": "dataset", "ref": ds.files[src_row], "campaignId": None}
    return {
        "matched": bool(matched),
        "fused": round(fused, 4),
        "cosine": round(float(cosine), 4),
        "hamming": int(hamming) if hamming < 99 else None,
        "source": source if matched else None,
        "nearest": source,  # informational: where the nearest photo is even when it is not a match
    }

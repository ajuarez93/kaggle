"""scripts/seed_demo.py against the in-memory store."""
import os
import subprocess
import sys

from conftest import BACKEND, DEMO_PHOTOS


def test_seed_demo_script_memory_mode():
    env = dict(os.environ, PAWTRUST_STORE="memory", DEMO_MODE="true")
    r = subprocess.run([sys.executable, os.path.join(BACKEND, "scripts", "seed_demo.py"), "--memory", "--photos-dir", DEMO_PHOTOS],
                       capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    out = r.stdout
    assert "clinics=12" in out and "campaigns=12" in out and "photos=28" in out and "uploaded=27" in out and "ledger=37" in out


def test_reseed_is_idempotent(fresh):
    import demo

    a = demo.reseed(upload_photos=True, photos_dir=DEMO_PHOTOS)
    b = demo.reseed(upload_photos=True, photos_dir=DEMO_PHOTOS)
    assert a["campaigns"] == b["campaigns"] == 12 and b["deleted"] > 0 and b["uploaded"] == 0
    pks = {k[0] for k in fresh.table().items}
    assert len([p for p in pks if p.startswith("CAMPAIGN#")]) == 12 and len([p for p in pks if p.startswith("CLINIC#")]) == 12
    assert len(fresh.bucket().objects) == 27
    # demo photos never enter the live index (fixture signals, no vectors)
    import dupindex

    lv = dupindex.live(force=True)
    assert lv.M.shape[0] == 0

# Santa 2026: build and run the Rust LNS engine (elf_lns) on 4 CPU cores. Private run.
import glob, os, shutil, subprocess, sys, time

def find(name):
    hits = glob.glob("/kaggle/input/**/" + name, recursive=True)
    if not hits:
        sys.exit("missing " + name)
    return hits[0]

T0 = time.time()
src = os.path.dirname(find("main.rs"))
puzzles = [p for p in glob.glob("/kaggle/input/**/puzzles.csv", recursive=True) if "rust-lns" not in p][0]
W = "/kaggle/working/elf"
os.makedirs(W + "/src", exist_ok=True)
shutil.copy(src + "/main.rs", W + "/src/main.rs")
shutil.copy(src + "/Cargo.toml", W + "/Cargo.toml")
env = dict(os.environ)
env["PATH"] = os.path.expanduser("~/.cargo/bin") + ":" + env["PATH"]
if not shutil.which("cargo", path=env["PATH"]):
    subprocess.run("curl -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal", shell=True, check=True)
subprocess.run(["cargo", "build", "--release", "-q"], cwd=W, env=env, check=True)
BIN = W + "/target/release/elf_lns"
print("built in %.0fs, nproc=%s" % (time.time() - T0, os.cpu_count()), flush=True)

def stage(name, inp, out, args):
    log = "/kaggle/working/%s.log" % name
    with open(log, "w") as f:
        subprocess.run([BIN, puzzles, inp, out] + [str(a) for a in args], stderr=f, check=True)
    lines = open(log).read().splitlines()
    for l in lines:
        if "NEW BEST" in l or "done" in l or "loaded" in l:
            print(name, l, flush=True)

seeds = src + "/seeds.csv"
# stage A: shared helpers + connected sets k<=5 + two-cone unions k<=6, every seed
stage("A", seeds, "/kaggle/working/outA.csv", [6600, 5, 4, 45, 3e7, "asc", 6, 4])
# stage B: seeds + stage-A best, connected sets k<=6, largest programs first
with open("/kaggle/working/seedsB.csv", "w") as f:
    f.write(open(seeds).read().rstrip("\n") + "\n")
    f.write("".join(open("/kaggle/working/outA.csv").read().splitlines(True)[1:]))
left = int(10200 - (time.time() - T0))
if left > 300:
    stage("B", "/kaggle/working/seedsB.csv", "/kaggle/working/outB.csv", [left, 6, 4, 25, 5e7, "desc", 0, 5])
    final = "/kaggle/working/outB.csv"
else:
    final = "/kaggle/working/outA.csv"
shutil.copy(final, "/kaggle/working/submission_rust.csv")
sys.path.insert(0, src)
from validate import score_file
print("final validate.py:", score_file(puzzles, "/kaggle/working/submission_rust.csv"), "elapsed %.0fs" % (time.time() - T0))

"""Builds our notebooks from the upstream public notebook (upstream/gga-agent-0-429.ipynb) plus src/.

    python3 -I generalist-gaming-agent/build_notebook.py            # every target
    python3 -I generalist-gaming-agent/build_notebook.py v2 diag    # some targets

Targets (every upstream cell is kept verbatim and in order; ours are added before "## 6. Submit"):
  v1        v1-actor-coach-fork.ipynb          upstream + src/robust_layer.py (submitted 2026-12-18, LB 0.346)
  v2        v2-clean-layer.ipynb               upstream + src/robust_layer_v2.py, ESCAPE_MEMORY = False
  v2e       v2-escape-memory.ipynb             upstream + src/robust_layer_v2.py, ESCAPE_MEMORY = True
  diag      kernels/diag/gga-diag-ab.ipynb     upstream + both layers; the Submit cell is replaced by an A/B run
                                               of the 4 sample games through the model path (commit run only)
  cache     kernels/cache-builder/gga-sglang-cache-builder.ipynb
                                               upstream with no prebuilt cache attached; the Submit cell is
                                               replaced by: wait for the model server, pack /tmp/sgl-intel
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
UPSTREAM = HERE / 'upstream' / 'gga-agent-0-429.ipynb'


def md(text):
    return {'cell_type': 'markdown', 'metadata': {}, 'source': text.splitlines(keepends=True)}


def code(text):
    return {'cell_type': 'code', 'metadata': {}, 'execution_count': None, 'outputs': [],
            'source': text.splitlines(keepends=True)}


CREDIT = """Fork of **[GGA Agent 0.429+](https://www.kaggle.com/code/ozertuu/gga-agent-0-429)** by Ertuğrul Özer (ozertuu),
public LB 0.429, pulled 2026-12-18. That notebook itself credits kindasomethin, kozykappa, nihilisticneuralnet,
lightningv08, Tong Hui Kang (sample-game solvers) and dfranzen (Qwen3.8-Flash-Next serving stack); see its
credit cells below, kept unchanged. Released on Kaggle under the platform default for public notebooks (Apache 2.0).
"""

INTRO_V1 = """# GGA v1: actor-coach fork + robustness layer (ajuarez93)

""" + CREDIT + """
All upstream cells run unchanged and in the same order, with the same model, dataset and kernel sources.
Added by us, before the Submit cell: a robustness layer around the agent for the **non-sample** games only
(the four scripted solvers are untouched):
- (a) watchdog: a model step that takes over 60 s gets a cheap fallback reply (hard limit 90 s);
- (b) start screen: a screen that has not changed since the game started gets Enter / Space / centre clicks;
- (c) stuck: a screen unchanged for 25 s gets the controls named in the brief;
- (d) every reply is checked with `gga.protocol.validate`; invalid replies and exceptions become valid fallbacks.
"""

INTRO_V2 = """# GGA v2{suffix}: actor-coach fork + thin safety layer (ajuarez93)

""" + CREDIT + """
All upstream cells run unchanged and in the same order, with the same model, dataset and kernel sources.
v1 (LB 0.346) added start-screen and stuck probes on top of the upstream start step and unstick; v2 removes them.
Added by us, before the Submit cell, for the **non-sample** games only:
- watchdog: a model step that takes over 75 s gets `skip` (hard limit 90 s); it should never fire in a healthy run;
- every reply is checked with `gga.protocol.validate`; invalid replies and exceptions become `skip`;
{escape}"""

ESCAPE_ON = """- escape memory: the input that took the game off a still menu / game-over screen (chosen by the start step's menu
  candidates) is replayed when the same still screen comes back in the same game (at most 2 tries), never while the
  agent waits in turn mode, commits a program or runs a controller.
"""
ESCAPE_OFF = "- escape memory: off in this version.\n"

ROUTER_V1 = """# v1 (ajuarez93): the same router as above, with the non-sample-game agent wrapped in the robustness layer.
from robust_layer import RobustLayer


class Agent(Dispatch):
    \"\"\"Sample games -> scripted solver (unchanged); every other game -> RobustLayer(start step + MODEL_AGENT).\"\"\"
    def __init__(self):
        super().__init__(fallback=RobustLayer(StartStepAgent()))
"""

ROUTER_V2 = """# v2 (ajuarez93): the same router as above, with the non-sample-game agent wrapped in the thin safety layer.
import robust_layer_v2
robust_layer_v2.ESCAPE_MEMORY = {escape}
from robust_layer_v2 import RobustLayer


class Agent(Dispatch):
    \"\"\"Sample games -> scripted solver (unchanged); every other game -> RobustLayer(start step + MODEL_AGENT).\"\"\"
    def __init__(self):
        super().__init__(fallback=RobustLayer(StartStepAgent()))
"""

DIAG = r'''# Diagnostic A/B (ajuarez93), commit run only. No GGAInferenceServer, nothing is submitted.
# Plays the 4 sample games through the MODEL path (game_id removed, no scripted solvers), so they stand in for
# hidden games, with three agents: control (upstream start step + Qwen, unchanged), v1 layer, v2 layer
# (escape memory on). Every decision is logged to /kaggle/working/diag/*.jsonl; a summary is printed at the end.
# There are no score readers in the participant kit, so this measures what each layer does, not the score.
import json, os, signal, subprocess, sys, time
from pathlib import Path
from gga import runner as R, lockstep as LS
from gga.client import GatewayClient
from gga.protocol import EpisodeEnded, Action
import robust_layer as RL1
import robust_layer_v2 as RL2
RL2.ESCAPE_MEMORY = True

DIAG_MIN = 5.0
GAMES = ['blarglike', 'cavebots', 'off_line', 'asteroid_capitalist']
OUT = Path('/kaggle/working/diag'); OUT.mkdir(parents=True, exist_ok=True)

if chromium.wait():
    print('warning: Chromium install returned an error')
MANAGER.wait_until(SERVE_AT_S)
_t = time.time()
while not MANAGER.ready() and time.time() - _t < 900:
    time.sleep(5)
print(f'diag starts at {time.time() - NOTEBOOK_START_TIME:.0f}s, model={MANAGER.state}', flush=True)

agents = {'control': StartStepAgent(), 'v1': RL1.RobustLayer(StartStepAgent()), 'v2': RL2.RobustLayer(StartStepAgent())}


def _gateway(game, port, out):
    env = dict(os.environ, DISPLAY=':99')
    return subprocess.Popen([sys.executable, '-m', 'gga.gateway', '--game', game, '--port', str(port),
                             '--video-dir', str(out / 'video'), '--minutes', str(DIAG_MIN)],
                            cwd=R.REPO, env=env, stdout=(out / 'gateway.log').open('w'),
                            stderr=subprocess.STDOUT, start_new_session=True)


def _inner_mode(agent):
    inner = getattr(agent, 'inner', agent)
    return (bool(getattr(inner, 'on_menu', False)), getattr(getattr(inner, 'gemma', None), 'mode', ''))


def play(arm, game):
    agent = agents[arm]
    out = OUT / arm / game; out.mkdir(parents=True, exist_ok=True)
    port = R._free_port(); client = GatewayClient(f'http://127.0.0.1:{port}')
    gw = _gateway(game, port, out)
    rec = {'arm': arm, 'game': game, 'steps': 0, 'robust': {}, 'modes': {}, 'slow': 0, 'max_s': 0.0,
           'errors': 0, 'tools': {}}
    try:
        if not R._wait_healthy(client, gw):
            rec['status'] = 'gateway_failed'; return rec
        tools = client.tools(); end = R._end_frame(game, DIAG_MIN)
        with (out / 'steps.jsonl').open('w') as log:
            while True:
                try:
                    obs = client.observe()
                except EpisodeEnded:
                    break
                if obs.info.get('remaining_s') == 0.0:
                    break
                if end is not None and obs.frame is not None and obs.frame + LS.CADENCE > end:
                    continue
                obs.info = {k: v for k, v in obs.info.items() if k != 'game_id'}
                t0 = time.monotonic()
                try:
                    act = agent.step(obs, tools)
                except Exception as e:
                    print(f'[diag] {arm}/{game} step raised {e!r}', flush=True)
                    act = Action('skip', {}, {'diag': 'exception'})
                dt = time.monotonic() - t0
                res = client.act(act)
                on_menu, mode = _inner_mode(agent)
                why = (act.meta or {}).get('robust') if isinstance(act.meta, dict) else None
                rec['steps'] += 1
                rec['max_s'] = max(rec['max_s'], dt)
                rec['slow'] += dt > 30
                rec['errors'] += not res.get('ok', False)
                rec['tools'][act.tool] = rec['tools'].get(act.tool, 0) + 1
                phase = 'p0_30s' if obs.elapsed_s < 30 else ('p30_120s' if obs.elapsed_s < 120 else 'p120s+')
                if why:
                    k = f'{why}@{phase}'; rec['robust'][k] = rec['robust'].get(k, 0) + 1
                k = f'{"menu" if on_menu else mode or "-"}@{phase}'; rec['modes'][k] = rec['modes'].get(k, 0) + 1
                log.write(json.dumps({'t': round(obs.elapsed_s, 2), 'tool': act.tool, 'params': act.params,
                                      'robust': why, 'menu': on_menu, 'mode': mode, 'agent_s': round(dt, 3),
                                      'ok': res.get('ok'), 'error': res.get('error')}, default=repr) + '\n')
        (out / 'final.jpg').write_bytes(obs.image)
        rec['status'] = 'ok'
    except Exception as e:
        rec['status'] = f'error: {e!r}'[:300]
    finally:
        try:
            stopped = client.stop(); rec['stop'] = {k: stopped.get(k) for k in ('score', 'raw_best', 'elapsed_s')}
        except Exception as e:
            rec['stop_error'] = repr(e)[:200]
        try:
            os.killpg(gw.pid, signal.SIGTERM); gw.wait(timeout=15)
        except Exception:
            pass
        try:
            os.killpg(gw.pid, signal.SIGKILL)
        except Exception:
            pass
    return rec


summary = []
arms = list(agents)
for gi, game in enumerate(GAMES):
    for arm in arms[gi % 3:] + arms[:gi % 3]:          # rotate the order so no arm always plays first
        t = time.time()
        rec = play(arm, game)
        rec['wall_s'] = round(time.time() - t)
        summary.append(rec)
        print('[diag]', json.dumps(rec, default=repr), flush=True)
        time.sleep(20)                                   # let a coach request of the previous arm drain
(OUT / 'summary.json').write_text(json.dumps(summary, indent=1, default=repr))
print(f'diag done at {time.time() - NOTEBOOK_START_TIME:.0f}s')
'''

CACHE = r'''# Our own SGLang + SM120 cache builder (ajuarez93), commit run only.
# Same notebook as upstream (same wheelhouse, model, drafter and server settings) but with NO prebuilt cache
# attached, so the cell above builds the venv and compiles every kernel (about 44 min). Once the server is up
# and warmed up, /tmp/sgl-intel/{venv,cache} is packed into /kaggle/working/sgl-intel-prebuilt.tar.zst, the file
# the agent's launch cell looks for under /kaggle/input. Packing follows ozertuu/gga-0-397-sglang-cache-builder.
import shutil
_t = time.time()
while not MANAGER.ready() and time.time() - NOTEBOOK_START_TIME < 110 * 60:
    time.sleep(10)
print(f'model={MANAGER.state} at {time.time() - NOTEBOOK_START_TIME:.0f}s', flush=True)
if MANAGER.ready() and Path('/tmp/sgl-intel/venv').is_dir() and Path('/tmp/sgl-intel/cache').is_dir():
    _t = time.time()
    if shutil.which('zstd'):
        _out = '/kaggle/working/sgl-intel-prebuilt.tar.zst'
        _cmd = f'tar -I "zstd -3 -T0" -cf {_out} -C /tmp/sgl-intel venv cache'
    else:
        _out = '/kaggle/working/sgl-intel-prebuilt.tar.gz'
        _cmd = f'tar -czf {_out} -C /tmp/sgl-intel venv cache'
    subprocess.run(_cmd, shell=True, check=True)
    print(f'packed {_out} in {time.time() - _t:.1f}s ({Path(_out).stat().st_size / 1e9:.2f} GB)')
    print(subprocess.run('du -sh /tmp/sgl-intel/venv /tmp/sgl-intel/cache; ls /tmp/sgl-intel/cache',
                         shell=True, capture_output=True, text=True).stdout)
else:
    print('model server not ready: nothing packed')
'''


def _cells():
    nb = json.loads(UPSTREAM.read_text())
    cells = nb['cells']
    submit = next(i for i, c in enumerate(cells)
                  if c['cell_type'] == 'markdown' and ''.join(c['source']).strip() == '## 6. Submit')
    return nb, cells, submit


def _layer(name):
    return code(f'%%writefile /kaggle/working/{name}.py\n' + (HERE / 'src' / f'{name}.py').read_text())


def _write(nb, cells, out):
    for c in cells:
        if c['cell_type'] == 'code':
            c['outputs'], c['execution_count'] = [], None
    nb['cells'] = cells
    nb['metadata'].pop('papermill', None)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + '\n')
    print(f'wrote {out.relative_to(HERE)}: {len(cells)} cells')


def build_v1():
    nb, cells, submit = _cells()
    added = [md('## 5b. v1 robustness layer (ajuarez93)'), _layer('robust_layer'), code(ROUTER_V1)]
    _write(nb, [md(INTRO_V1)] + cells[:submit] + added + cells[submit:], HERE / 'v1-actor-coach-fork.ipynb')


def build_v2(escape):
    nb, cells, submit = _cells()
    intro = INTRO_V2.format(suffix='e' if escape else '', escape=ESCAPE_ON if escape else ESCAPE_OFF)
    added = [md('## 5b. v2 thin safety layer (ajuarez93)'), _layer('robust_layer_v2'),
             code(ROUTER_V2.format(escape=escape))]
    out = HERE / ('v2-escape-memory.ipynb' if escape else 'v2-clean-layer.ipynb')
    _write(nb, [md(intro)] + cells[:submit] + added + cells[submit:], out)


def build_diag():
    nb, cells, submit = _cells()
    intro = md('# GGA diagnostic A/B (ajuarez93, private)\n\n' + CREDIT +
               '\nCommit run only: the Submit cell is replaced by an A/B run of the sample games through the model path.\n')
    added = [md('## 5b. layers v1 and v2 (ajuarez93)'), _layer('robust_layer'), _layer('robust_layer_v2'),
             md('## 6. Diagnostic A/B'), code(DIAG)]
    _write(nb, [intro] + cells[:submit] + added, HERE / 'kernels' / 'diag' / 'gga-diag-ab.ipynb')


def build_cache():
    nb, cells, submit = _cells()
    intro = md('# GGA SGLang + SM120 cache builder (ajuarez93)\n\n' + CREDIT +
               '\nCommit run only: builds the cache from scratch and packs it as this kernel\'s output.\n')
    added = [md('## 6. Pack the cache'), code(CACHE)]
    _write(nb, [intro] + cells[:submit] + added,
           HERE / 'kernels' / 'cache-builder' / 'gga-sglang-cache-builder.ipynb')


TARGETS = {'v1': build_v1, 'v2': lambda: build_v2(False), 'v2e': lambda: build_v2(True),
           'diag': build_diag, 'cache': build_cache}

if __name__ == '__main__':
    for name in sys.argv[1:] or TARGETS:
        TARGETS[name]()

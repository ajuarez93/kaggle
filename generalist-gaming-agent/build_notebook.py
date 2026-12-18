"""Builds v1-actor-coach-fork.ipynb from the upstream public notebook plus src/robust_layer.py.

    python3 -I generalist-gaming-agent/build_notebook.py

Every upstream cell is kept verbatim and in order. Added: one markdown cell at the top (provenance),
and two cells right before the final "Submit" section: the robustness layer (written to
/kaggle/working/robust_layer.py) and a router that wraps the non-sample-game agent with it.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
UPSTREAM = HERE / 'upstream' / 'gga-agent-0-429.ipynb'
OUT = HERE / 'v1-actor-coach-fork.ipynb'


def md(text):
    return {'cell_type': 'markdown', 'metadata': {}, 'source': text.splitlines(keepends=True)}


def code(text):
    return {'cell_type': 'code', 'metadata': {}, 'execution_count': None, 'outputs': [],
            'source': text.splitlines(keepends=True)}


INTRO = """# GGA v1: actor-coach fork + robustness layer (ajuarez93)

Fork of **[GGA Agent 0.429+](https://www.kaggle.com/code/ozertuu/gga-agent-0-429)** by Ertuğrul Özer (ozertuu),
public LB 0.429, pulled 2026-12-18. That notebook itself credits kindasomethin, kozykappa, nihilisticneuralnet,
lightningv08, Tong Hui Kang (sample-game solvers) and dfranzen (Qwen3.8-Flash-Next serving stack); see its
credit cells below, kept unchanged. Released on Kaggle under the platform default for public notebooks (Apache 2.0).

All upstream cells run unchanged and in the same order, with the same model, dataset and kernel sources.
Added by us, before the Submit cell: a robustness layer around the agent for the **non-sample** games only
(the four scripted solvers are untouched):
- (a) watchdog: a model step that takes over 60 s gets a cheap fallback reply (hard limit 90 s);
- (b) start screen: a screen that has not changed since the game started gets Enter / Space / centre clicks;
- (c) stuck: a screen unchanged for 25 s gets the controls named in the brief;
- (d) every reply is checked with `gga.protocol.validate`; invalid replies and exceptions become valid fallbacks.
"""

ROUTER = """# v1 (ajuarez93): the same router as above, with the non-sample-game agent wrapped in the robustness layer.
from robust_layer import RobustLayer


class Agent(Dispatch):
    \"\"\"Sample games -> scripted solver (unchanged); every other game -> RobustLayer(start step + MODEL_AGENT).\"\"\"
    def __init__(self):
        super().__init__(fallback=RobustLayer(StartStepAgent()))
"""


def main():
    nb = json.loads(UPSTREAM.read_text())
    cells = nb['cells']
    submit = next(i for i, c in enumerate(cells)
                  if c['cell_type'] == 'markdown' and ''.join(c['source']).strip() == '## 6. Submit')
    layer = (HERE / 'src' / 'robust_layer.py').read_text()
    added = [md('## 5b. v1 robustness layer (ajuarez93)'),
             code('%%writefile /kaggle/working/robust_layer.py\n' + layer),
             code(ROUTER)]
    cells = [md(INTRO)] + cells[:submit] + added + cells[submit:]
    for c in cells:
        if c['cell_type'] == 'code':
            c['outputs'], c['execution_count'] = [], None
    nb['cells'] = cells
    nb['metadata'].pop('papermill', None)
    OUT.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + '\n')
    print(f'wrote {OUT.name}: {len(cells)} cells (upstream {len(json.loads(UPSTREAM.read_text())["cells"])})')


if __name__ == '__main__':
    main()

"""Collect the small artifacts for the public write-up (v6-public-writeup.ipynb) into name-that-llm/artifacts-ds/.
Paths are local to the machine where v6/v7 were fetched: the v6 adapter folder, the v4 valid scores, the v7 oof_report.json files
extracted from the SageMaker output tarballs, and the stdout of local/group_assign_check.py (the grouping sweep)."""
import json, shutil, numpy as np, pandas as pd
R = '/Volumes/PortableSSD/dev/kaggle/name-that-llm/'
OUT = R + 'artifacts-ds/'
A6 = '/Volumes/PortableSSD/dev/kaggle-data/adapters/ntl-qwen3-8b-cls-v6/'
A4 = '/Volumes/PortableSSD/dev/kaggle-data/adapters/ntl-qwen3-4b-lora-v4/'
S = '/Volumes/PortableSSD/dev/claude-tmp/claude-501/-Users-josealfonsoguerrerojuarez-Sites-Itzamnai-ajuarez-i2zeta-ajuarez93-web/1a92651d-8c82-445e-8efc-218f94171288/scratchpad/ntl-public/'
rows = [json.loads(l) for l in open(R + 'local/data_cls/official.jsonl')]
classes = json.load(open(A6 + 'meta.json'))['classes']
train = pd.read_csv('/Volumes/PortableSSD/dev/kaggle-data/name-that-llm/train.csv')
cls2id = {c: i for i, c in enumerate(classes)}
assert classes == sorted(train['model'].unique())
# official rows: id, prompt_id, label, fold (same order as the OOF arrays)
off = pd.DataFrame({'id': [r['id'] for r in rows], 'prompt_id': [r['prompt_id'] for r in rows],
                    'label': [r['label'] for r in rows], 'fold': [r['fold'] for r in rows]})
chk = train.set_index('id').loc[off['id']]
assert (chk['model'].map(cls2id).values == off['label'].values).all() and (chk['prompt_id'].values == off['prompt_id'].values).all()
off.to_csv(OUT + 'official_rows.csv', index=False)
json.dump({'classes': classes}, open(OUT + 'classes.json', 'w'), indent=1)
# v6 OOF logits + report; v7 reports (fold 0 only)
o = np.load(A6 + 'oof_logits.npy'); assert o.shape == (len(off), 18) and np.isfinite(o).all()
np.save(OUT + 'oof_logits_v6.npy', o)
shutil.copy(A6 + 'oof_report.json', OUT + 'oof_report_v6.json')
for d, name in (('v7a', 'oof_report_v7_s2_3ep.json'), ('v7b', 'oof_report_v7_s2_2ep.json')):
    shutil.copy(S + d + '/oof_report.json', OUT + name)
# v3 OOF probabilities (same folds)
v3 = np.load(R + 'local/v3_oof_probs.npy'); assert v3.shape == o.shape
np.save(OUT + 'v3_oof_probs.npy', v3)
pd.DataFrame({'rho_external_share': [0.2, 0.65, 0.8, 0.9, 0.95], 'oof_ba': [0.3712, 0.4709, 0.4931, 0.5046, 0.5038]}).to_csv(OUT + 'v3_rho_sweep.csv', index=False)
# v4 fold-0 validation scores (540 rows); recover ids from train.csv order
d4 = json.load(open(A4 + 'valid_scores.json')); vp = set(json.load(open(A4 + 'meta.json'))['valid_prompts'])
va = train[train['prompt_id'].isin(vp)]
assert len(va) == len(d4['y_true']) and (va['model'].map(cls2id).values == np.array(d4['y_true'])).all()
assert set(va['prompt_id']) == set(off.loc[off['fold'] == 0, 'prompt_id'])
json.dump({'ids': va['id'].tolist(), 'y_true': d4['y_true'], 'scores': d4['scores'], 'classes': d4['classes'],
           'balanced_accuracy': d4['balanced_accuracy_final'], 'note': 'Qwen3-4B LoRA (v4): summed log-probability of each class name on the fold-0 rows (GroupKFold by prompt_id); same 540 rows as fold 0 of official_rows.csv'},
          open(OUT + 'v4_valid_fold0.json', 'w'))
# grouping sweep as run on the OOF logits (local/group_assign_check.py)
txt = open(S.replace('scratchpad/ntl-public/', 'tasks/bknzjgwkj.output')).read().splitlines()
recs, cur = [], None
for line in txt:
    p = line.split()
    if not p: continue
    if p[0] in ('full', '8/prompt', '4/prompt'):
        cur = {'subset': '18/prompt' if p[0] == 'full' else p[0], 'n': int(p[p.index('n') + 1]), 'base_ba': float(p[-1])}
    elif p[0] == 'thr':
        recs.append({**cur, 'thr': float(p[1]), 'clusters': int(p[3]), 'ari': float(p[5]), 'ba': float(p[7])})
pd.DataFrame(recs).to_csv(OUT + 'group_sweep.csv', index=False); print(len(recs), 'sweep rows')
versions = [
 {'version': 'v1', 'label': 'TF-IDF + LogReg', 'local': 0.3438, 'public': 0.339, 'date': '2026-12-17', 'local_note': '5-fold grouped OOF'},
 {'version': 'v3', 'label': 'open pool + hashed TF-IDF + SGD, Sinkhorn', 'local': 0.5105, 'public': 0.438, 'date': '2026-12-18', 'local_note': '5-fold grouped OOF (v3 notebook folds)'},
 {'version': 'v4', 'label': 'Qwen3-4B LoRA, class-name log-likelihood', 'local': 0.5074, 'public': 0.535, 'date': '2026-12-19', 'local_note': 'fold 0 only (540 rows)'},
 {'version': 'v5', 'label': 'geometric blend v3 + v4', 'local': 0.6056, 'public': 0.558, 'date': '2026-12-19', 'local_note': 'fold 0 only (540 rows), Sinkhorn 0.5'},
 {'version': 'v6b', 'label': 'Qwen3-8B 24-layer LoRA classifier + prompt groups', 'local': 0.6387, 'public': 0.577, 'date': '2026-12-20', 'local_note': '5-fold grouped OOF, before the group assignment (0.78 after, with full groups)'},
]
json.dump(versions, open(OUT + 'versions.json', 'w'), indent=1)
json.dump({'title': 'Name That LLM: v6 write-up artifacts (OOF logits, fold scores, sweeps)', 'id': 'ajuarez93/ntl-v6-artifacts',
           'licenses': [{'name': 'apache-2.0'}]}, open(OUT + 'dataset-metadata.json', 'w'), indent=1)
open(OUT + 'README.md', 'w').write('''# Name That LLM: v6 write-up artifacts

Small files that let the public write-up notebook (`v6-public-writeup.ipynb`) rebuild every chart on CPU without running the 8B model.
All arrays are aligned with `official_rows.csv` (2,699 official train rows; `fold` = GroupKFold(5) by `prompt_id`; `label` = index into `classes.json`).

| File | What it is |
|---|---|
| `official_rows.csv` | id, prompt_id, label, fold of the 2,699 official rows (text is joined from the competition `train.csv`) |
| `classes.json` | the 18 class names, sorted |
| `oof_logits_v6.npy` | out-of-fold logits of the v6 classifier (Qwen3-8B-Base, 24 layers, LoRA r16, classification head), 2699 x 18 |
| `oof_report_v6.json` | per-fold balanced accuracy after stage 1 (open pool only) and after stage 2 (official rows), and the training arguments |
| `oof_report_v7_s2_2ep.json`, `oof_report_v7_s2_3ep.json` | the two v7 runs (longer stage 1), fold 0 only |
| `v3_oof_probs.npy` | out-of-fold probabilities of the v3 model (open pool + hashed TF-IDF + SGD) on the same folds, 2699 x 18 |
| `v3_rho_sweep.csv` | v3 OOF balanced accuracy when the external pool gets a share rho of each class weight |
| `v4_valid_fold0.json` | v4 (Qwen3-4B LoRA) class-name log-likelihood scores on the 540 fold-0 rows |
| `group_sweep.csv` | prompt-group recovery sweep on the v6 OOF logits: threshold vs clusters, ARI and balanced accuracy for 18, 8 and 4 passages per prompt |
| `versions.json` | local and public scores per submitted version |
''')
import os; print(sorted(os.listdir(OUT))); print('total KB', sum(os.path.getsize(OUT + f) for f in os.listdir(OUT)) // 1024)

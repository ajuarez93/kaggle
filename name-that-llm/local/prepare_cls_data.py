"""Build the data for the v6 classification-head LoRA (sagemaker/train_cls.py).

Outputs in local/data_cls/:
  pool.jsonl      {"text", "label", "w"}: open-pool passages, up to --per-class per model, sampled by fidelity weight w
  official.jsonl  {"id", "text", "label", "prompt_id", "fold"}: all 2,699 official rows, fold = GroupKFold(5) by prompt_id
                  (same split as v3 and as the 540-row v4 validation, which is fold 0)
  meta.json       classes, counts, options
Pool rows regenerated from train prompts (flag_train_prompt_regen / flag_near_train_prompt) are dropped by default, so the
5-fold OOF on the official rows stays honest (the model must not see the held-out prompts' topics through the pool).
Run: python3 prepare_cls_data.py --per-class 10000
"""
import argparse, json, os
import numpy as np, pandas as pd
from sklearn.model_selection import GroupKFold

D = '/Volumes/PortableSSD/dev/kaggle-data'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data_cls')


def main(per_class, keep_train_prompt_rows):
    train = pd.read_csv(f'{D}/name-that-llm/train.csv')
    classes = sorted(train['model'].unique()); c2i = {c: i for i, c in enumerate(classes)}
    cols = ['text', 'model', 'w', 'flag_train_prompt_regen', 'flag_near_train_prompt']
    pool = pd.read_parquet(f'{D}/name-that-llm-open-pool/ntl_open_pool.parquet', columns=cols)
    pool = pool[pool['model'].isin(classes)].dropna(subset=['text'])
    pool = pool[~pool['text'].isin(set(train['text']))]
    n0 = len(pool)
    if not keep_train_prompt_rows:
        bad = pool['flag_train_prompt_regen'].fillna(False).astype(bool) | pool['flag_near_train_prompt'].fillna(False).astype(bool)
        pool = pool[~bad]
    print(f'pool rows {n0} -> {len(pool)} after dropping train-prompt rows')
    rng = np.random.default_rng(42); parts = []
    for m, g in pool.groupby('model'):
        k = min(per_class, len(g)); p = g['w'].clip(lower=0.05).values; p = p / p.sum()
        parts.append(g.iloc[rng.choice(len(g), size=k, replace=False, p=p)])
    pool = pd.concat(parts, ignore_index=True).sample(frac=1, random_state=42)

    fold = np.full(len(train), -1)
    for f, (_, va) in enumerate(GroupKFold(n_splits=5).split(train, train['model'], groups=train['prompt_id'])):
        fold[va] = f

    os.makedirs(OUT, exist_ok=True)
    with open(f'{OUT}/pool.jsonl', 'w') as fh:
        for t, m, w in zip(pool['text'], pool['model'], pool['w']):
            fh.write(json.dumps({'text': str(t), 'label': c2i[m], 'w': float(w)}) + '\n')
    with open(f'{OUT}/official.jsonl', 'w') as fh:
        for r, f in zip(train.itertuples(), fold):
            fh.write(json.dumps({'id': r.id, 'text': str(r.text), 'label': c2i[r.model], 'prompt_id': r.prompt_id, 'fold': int(f)}) + '\n')
    meta = {'classes': classes, 'per_class': per_class, 'keep_train_prompt_rows': keep_train_prompt_rows,
            'n_pool': len(pool), 'pool_per_class': pool['model'].value_counts().reindex(classes).tolist(), 'n_official': len(train)}
    json.dump(meta, open(f'{OUT}/meta.json', 'w'), indent=1)
    print(json.dumps({k: meta[k] for k in ('n_pool', 'pool_per_class', 'n_official')}))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--per-class', type=int, default=10000)
    ap.add_argument('--keep-train-prompt-rows', action='store_true')
    a = ap.parse_args(); main(a.per_class, a.keep_train_prompt_rows)

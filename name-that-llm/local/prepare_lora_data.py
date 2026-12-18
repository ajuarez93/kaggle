"""Build MLX-LM LoRA data for Name That LLM.

Output: local/data/{train,valid,test}.jsonl in mlx_lm chat format ({"messages": [user prompt, assistant model name]}). Validation = official train rows of a held-out set of
prompts (GroupKFold by prompt_id, fold 0); pool rows never enter validation.
Run: python3 prepare_lora_data.py --per-class 20000
"""
import argparse, json, os
import numpy as np, pandas as pd
from sklearn.model_selection import GroupKFold

D = '/Volumes/PortableSSD/dev/kaggle-data'
OUT = os.path.join(os.path.dirname(__file__), 'data')
PROMPT = "Which language model wrote this passage? Answer with the model name only.\n\nPassage:\n{t}\n\nModel:"

def main(per_class, max_chars):
    train = pd.read_csv(f'{D}/name-that-llm/train.csv')
    test = pd.read_csv(f'{D}/name-that-llm/test.csv')
    classes = sorted(train['model'].unique())
    pool = pd.read_parquet(f'{D}/name-that-llm-open-pool/ntl_open_pool.parquet', columns=['text', 'model', 'w'])
    pool = pool[pool['model'].isin(classes)].dropna(subset=['text'])
    pool = pool[~pool['text'].isin(set(train['text']))]
    rng = np.random.default_rng(42)
    parts = []
    for m, g in pool.groupby('model'):
        k = min(per_class, len(g)); p = g['w'].clip(lower=0.05).values; p = p / p.sum()
        parts.append(g.iloc[rng.choice(len(g), size=k, replace=False, p=p)])
    pool = pd.concat(parts, ignore_index=True)

    tr_idx, va_idx = next(GroupKFold(n_splits=5).split(train, train['model'], groups=train['prompt_id']))
    off_tr, off_va = train.iloc[tr_idx], train.iloc[va_idx]

    os.makedirs(OUT, exist_ok=True)
    def dump(df, name, repeat=1):
        with open(f'{OUT}/{name}.jsonl', 'w') as f:
            for _ in range(repeat):
                for t, m in zip(df['text'], df['model']):
                    f.write(json.dumps({'messages': [{'role': 'user', 'content': PROMPT.format(t=str(t)[:max_chars])}, {'role': 'assistant', 'content': m}]}) + '\n')
    train_df = pd.concat([pool[['text', 'model']], off_tr[['text', 'model']]], ignore_index=True).sample(frac=1, random_state=42)
    dump(train_df, 'train')
    # official rows are the distribution we care about: repeat them 3x inside the training file
    with open(f'{OUT}/train.jsonl', 'a') as f:
        for _ in range(2):
            for t, m in zip(off_tr['text'], off_tr['model']):
                f.write(json.dumps({'messages': [{'role': 'user', 'content': PROMPT.format(t=str(t)[:max_chars])}, {'role': 'assistant', 'content': m}]}) + '\n')
    dump(off_va, 'valid')
    dump(test.assign(model=''), 'test')
    json.dump({'classes': classes, 'per_class': per_class, 'n_train': len(train_df) + 2 * len(off_tr), 'n_valid': len(off_va),
               'valid_prompts': sorted(off_va['prompt_id'].unique().tolist())}, open(f'{OUT}/meta.json', 'w'), indent=1)
    print('train rows', len(train_df) + 2 * len(off_tr), 'valid rows', len(off_va), 'classes', len(classes))

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--per-class', type=int, default=20000); ap.add_argument('--max-chars', type=int, default=1500)
    a = ap.parse_args(); main(a.per_class, a.max_chars)

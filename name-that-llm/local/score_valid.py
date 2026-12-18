"""Score a LoRA adapter on the held-out validation prompts by ranking the 18 class names.

For each validation passage, the score of class c is the summed log-probability of the tokens of
c as the assistant reply; the prediction is the argmax. Reports balanced accuracy and per-class recall.
Run: python3 score_valid.py --adapter /Volumes/PortableSSD/dev/kaggle-data/adapters/ntl-qwen3-4b-lora-v4 [--limit 200]
"""
import argparse, json, os
import numpy as np
import mlx.core as mx
from mlx_lm import load
from sklearn.metrics import balanced_accuracy_score, classification_report

HERE = os.path.dirname(os.path.abspath(__file__))

def main(adapter, limit, model_name):
    meta = json.load(open(f'{HERE}/data/meta.json')); classes = meta['classes']
    model, tok = load(model_name, adapter_path=adapter)
    rows = [json.loads(l) for l in open(f'{HERE}/data/valid.jsonl')][:limit or None]
    # token ids of each candidate completion, after the shared chat prefix
    cand = [tok.encode(c, add_special_tokens=False) for c in classes]
    y_true, y_pred = [], []
    for i, r in enumerate(rows):
        user = r['messages'][0]['content']; truth = r['messages'][1]['content']
        prefix = tok.apply_chat_template([{'role': 'user', 'content': user}], tokenize=True, add_generation_prompt=True, enable_thinking=False)
        scores = []
        for ids in cand:
            seq = mx.array([prefix + ids])
            logits = model(seq)[0]                                   # (T, V)
            logp = logits - mx.logsumexp(logits, axis=-1, keepdims=True)
            n = len(ids); start = len(prefix) - 1
            s = sum(float(logp[start + j, ids[j]]) for j in range(n))
            scores.append(s)
        y_true.append(classes.index(truth)); y_pred.append(int(np.argmax(scores)))
        if (i + 1) % 50 == 0:
            print(f'{i+1}/{len(rows)} running bal acc {balanced_accuracy_score(y_true, y_pred):.4f}', flush=True)
    print(f'balanced accuracy on {len(rows)} held-out rows: {balanced_accuracy_score(y_true, y_pred):.4f}')
    print(classification_report(y_true, y_pred, target_names=classes, digits=3, zero_division=0))

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--adapter', required=True); ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--model', default='mlx-community/Qwen3-4B-4bit')
    a = ap.parse_args(); main(a.adapter, a.limit, a.model)

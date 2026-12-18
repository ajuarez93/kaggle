"""SageMaker training script: LoRA fine-tune of a causal LM to name the model behind a passage.

Data (channel "train"): train.jsonl / valid.jsonl in chat format {"messages": [user, assistant]} and meta.json
(from local/prepare_lora_data.py). Loss is computed on the assistant tokens only. Validation = balanced accuracy
obtained by ranking the 18 class names by log-likelihood (the same scoring used at inference on Kaggle).
Outputs (/opt/ml/model): the LoRA adapter, the tokenizer, meta.json and valid_scores.json.
"""
import argparse, json, math, os, time, random
import numpy as np
import torch
from torch.utils.data import Dataset, DataLoader
from transformers import AutoTokenizer, AutoModelForCausalLM, get_cosine_schedule_with_warmup
from peft import LoraConfig, get_peft_model
from sklearn.metrics import balanced_accuracy_score

def parse():
    p = argparse.ArgumentParser()
    p.add_argument('--model_name', default='Qwen/Qwen3-4B-Base')
    p.add_argument('--epochs', type=float, default=1.0)
    p.add_argument('--batch_size', type=int, default=16)
    p.add_argument('--grad_accum', type=int, default=1)
    p.add_argument('--lr', type=float, default=1e-4)
    p.add_argument('--max_len', type=int, default=384)
    p.add_argument('--lora_r', type=int, default=16)
    p.add_argument('--lora_alpha', type=int, default=32)
    p.add_argument('--eval_every', type=int, default=2000)
    p.add_argument('--max_steps', type=int, default=0)
    p.add_argument('--stage2_steps', type=int, default=0, help='extra steps on official.jsonl only (the competition distribution)')
    p.add_argument('--stage2_lr', type=float, default=3e-5)
    p.add_argument('--stage2_eval_every', type=int, default=100)
    p.add_argument('--train_dir', default=os.environ.get('SM_CHANNEL_TRAIN', '/opt/ml/input/data/train'))
    p.add_argument('--init_adapter_dir', default=os.environ.get('SM_CHANNEL_ADAPTER', ''), help='resume from a saved LoRA adapter (channel "adapter")')
    p.add_argument('--model_dir', default=os.environ.get('SM_MODEL_DIR', '/opt/ml/model'))
    return p.parse_args()

def read_jsonl(path):
    with open(path) as f:
        return [json.loads(l) for l in f]

class ChatDS(Dataset):
    def __init__(self, rows, tok, max_len):
        self.items = []
        for r in rows:
            user, ans = r['messages'][0]['content'], r['messages'][1]['content']
            p_ids = tok.encode(user + '\n', add_special_tokens=False)[: max_len - 12]
            a_ids = tok.encode(' ' + ans, add_special_tokens=False) + [tok.eos_token_id]
            ids = p_ids + a_ids
            labels = [-100] * len(p_ids) + a_ids
            self.items.append((ids, labels))
    def __len__(self): return len(self.items)
    def __getitem__(self, i): return self.items[i]

def collate(batch, pad_id):
    L = max(len(ids) for ids, _ in batch)
    inp = torch.full((len(batch), L), pad_id); lab = torch.full((len(batch), L), -100); att = torch.zeros((len(batch), L), dtype=torch.long)
    for i, (ids, labels) in enumerate(batch):
        inp[i, :len(ids)] = torch.tensor(ids); lab[i, :len(ids)] = torch.tensor(labels); att[i, :len(ids)] = 1
    return inp, att, lab

@torch.no_grad()
def score_valid(model, tok, rows, classes, max_len, device, limit=None):
    model.eval()
    cand = [tok.encode(' ' + c, add_special_tokens=False) for c in classes]
    y_true, y_pred, all_scores = [], [], []
    for r in rows[:limit]:
        user, ans = r['messages'][0]['content'], r['messages'][1]['content']
        p_ids = tok.encode(user + '\n', add_special_tokens=False)[: max_len - 12]
        seqs = [p_ids + c for c in cand]; L = max(map(len, seqs))
        inp = torch.full((len(seqs), L), tok.pad_token_id); att = torch.zeros((len(seqs), L), dtype=torch.long)
        for i, s in enumerate(seqs):
            inp[i, :len(s)] = torch.tensor(s); att[i, :len(s)] = 1
        logits = model(input_ids=inp.to(device), attention_mask=att.to(device)).logits.float()
        logp = torch.log_softmax(logits, -1)
        scores = []
        for i, c in enumerate(cand):
            start = len(p_ids) - 1
            scores.append(sum(logp[i, start + j, c[j]].item() for j in range(len(c))))
        y_true.append(classes.index(ans)); y_pred.append(int(np.argmax(scores))); all_scores.append(scores)
    model.train()
    return balanced_accuracy_score(y_true, y_pred), y_true, y_pred, all_scores

def main():
    a = parse(); random.seed(42); torch.manual_seed(42)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    meta = json.load(open(os.path.join(a.train_dir, 'meta.json'))); classes = meta['classes']
    tok = AutoTokenizer.from_pretrained(a.model_name)
    if tok.pad_token_id is None: tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(a.model_name, torch_dtype=torch.bfloat16, attn_implementation='sdpa').to(device)
    model.gradient_checkpointing_enable(); model.enable_input_require_grads()
    if a.init_adapter_dir and os.path.exists(os.path.join(a.init_adapter_dir, 'adapter_config.json')):
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, a.init_adapter_dir, is_trainable=True)
        print('resumed LoRA adapter from', a.init_adapter_dir, flush=True)
    else:
        lcfg = LoraConfig(r=a.lora_r, lora_alpha=a.lora_alpha, lora_dropout=0.05, bias='none', task_type='CAUSAL_LM',
                          target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj'])
        model = get_peft_model(model, lcfg)
    model.print_trainable_parameters()

    valid_rows = read_jsonl(os.path.join(a.train_dir, 'valid.jsonl'))
    best = -1.0

    def fit(rows, total, lr, eval_every, tag):
        """One training stage: cosine schedule over `total` optimizer steps; keeps the best checkpoint by validation."""
        nonlocal best
        ds = ChatDS(rows, tok, a.max_len)
        dl = DataLoader(ds, batch_size=a.batch_size, shuffle=True, collate_fn=lambda b: collate(b, tok.pad_token_id), num_workers=2, drop_last=True)
        opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=lr, weight_decay=0.0, betas=(0.9, 0.99))
        sch = get_cosine_schedule_with_warmup(opt, int(0.03 * total), total)
        print(f'[{tag}] train rows {len(ds)}  steps {total}  lr {lr:.1e}  valid rows {len(valid_rows)}', flush=True)
        step, micro, t0, run_loss = 0, 0, time.time(), 0.0
        model.train()
        while step < total:
            for inp, att, lab in dl:
                out = model(input_ids=inp.to(device), attention_mask=att.to(device), labels=lab.to(device))
                (out.loss / a.grad_accum).backward(); run_loss += out.loss.item(); micro += 1
                if micro % a.grad_accum: continue
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step(); sch.step(); opt.zero_grad(set_to_none=True); step += 1
                if step % 50 == 0:
                    print(f'[{tag}] step {step}/{total} loss {run_loss / (50 * a.grad_accum):.4f} lr {sch.get_last_lr()[0]:.2e} {(time.time() - t0) / step:.2f}s/step', flush=True); run_loss = 0.0
                if step % eval_every == 0 or step == total:
                    ba, *_ = score_valid(model, tok, valid_rows, classes, a.max_len, device, limit=200 if step < total else None)
                    print(f'[{tag}] step {step}: valid balanced accuracy {ba:.4f}', flush=True)
                    if ba > best:
                        best = ba; model.save_pretrained(a.model_dir); tok.save_pretrained(a.model_dir)
                if step >= total: break

    train_rows = read_jsonl(os.path.join(a.train_dir, 'train.jsonl'))
    total = int((len(train_rows) // a.batch_size) * a.epochs) // a.grad_accum
    if a.max_steps: total = min(total, a.max_steps)
    if total > 0: fit(train_rows, total, a.lr, a.eval_every, 'stage1')
    del train_rows
    if a.stage2_steps > 0:
        # second stage on the official competition rows only: the pool is a different distribution (v3 needed a 5x official boost)
        fit(read_jsonl(os.path.join(a.train_dir, 'official.jsonl')), a.stage2_steps, a.stage2_lr, a.stage2_eval_every, 'stage2')

    ba, y_true, y_pred, scores = score_valid(model, tok, valid_rows, classes, a.max_len, device)
    print(f'final valid balanced accuracy {ba:.4f} (best checkpoint {best:.4f})', flush=True)
    json.dump({'classes': classes, 'balanced_accuracy_final': ba, 'balanced_accuracy_best': best, 'y_true': y_true, 'y_pred': y_pred,
               'scores': scores, 'args': vars(a)}, open(os.path.join(a.model_dir, 'valid_scores.json'), 'w'))
    json.dump(meta, open(os.path.join(a.model_dir, 'meta.json'), 'w'))

if __name__ == '__main__':
    main()

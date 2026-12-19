"""SageMaker training script (v6): LoRA + 18-way classification head on a truncated decoder.

Why: v4 ranked the class names by generative log-likelihood (Qwen3-4B, 0.535 public). Public repos report 0.61-0.62 public
for a single Qwen3-8B LoRA *classifier* (mean-pooled hidden states from several depths, truncated to ~24 layers, pool
stage then official stage), and 0.60+ when blended with a TF-IDF model.

Model: base decoder truncated to --n_layers layers; LoRA (r, alpha) on every linear layer of the kept layers; head =
per-depth LayerNorm on the masked mean of the hidden states at --pool_layers, softmax-weighted sum, dropout, Linear(18).
Stage 1 (--stage1_epochs over pool.jsonl): class-balanced cross-entropy with label smoothing. Saved to /opt/ml/checkpoints
every --ckpt_every steps, so a spot interruption resumes where it stopped.
Stage 2 (--stage2_epochs over official.jsonl): for each fold in --folds, restart from the stage-1 weights, train on the
official rows of the other folds, predict the held-out fold (OOF logits). Fold -1 = all official rows (final model).
Outputs (/opt/ml/model): stage2_fold{k}/ (adapter + head.pt) per fold, oof_logits.npy, oof_report.json, meta.json.

Data channel "train" (local/prepare_cls_data.py): pool.jsonl, official.jsonl, meta.json.
"""
import argparse, json, math, os, random, time
import numpy as np
import torch, torch.nn as nn, torch.nn.functional as F
from torch.utils.data import DataLoader
from transformers import AutoTokenizer, AutoModelForCausalLM, get_cosine_schedule_with_warmup
from peft import LoraConfig, get_peft_model, set_peft_model_state_dict, get_peft_model_state_dict
from sklearn.metrics import balanced_accuracy_score

DEV = 'cuda' if torch.cuda.is_available() else 'cpu'  # CPU only for smoke tests


def parse():
    p = argparse.ArgumentParser()
    p.add_argument('--model_name', default='Qwen/Qwen3-8B-Base')
    p.add_argument('--n_layers', type=int, default=24, help='keep the first N decoder layers (0 = all)')
    p.add_argument('--pool_layers', default='6,12,18,24', help='hidden-state indices (1-based layer outputs) to mean-pool')
    p.add_argument('--max_len', type=int, default=384)
    p.add_argument('--max_chars', type=int, default=1500)
    p.add_argument('--batch_size', type=int, default=16)
    p.add_argument('--grad_accum', type=int, default=1)
    p.add_argument('--lora_r', type=int, default=16)
    p.add_argument('--lora_alpha', type=int, default=32)
    p.add_argument('--lr', type=float, default=1e-4)
    p.add_argument('--head_lr', type=float, default=1e-3)
    p.add_argument('--label_smoothing', type=float, default=0.05)
    p.add_argument('--stage1_epochs', type=float, default=1.0)
    p.add_argument('--stage1_max_steps', type=int, default=0)
    p.add_argument('--stage2_epochs', type=float, default=2.0)
    p.add_argument('--stage2_lr', type=float, default=5e-5)
    p.add_argument('--folds', default='0,1,2,3,4,-1', help='official folds to hold out in stage 2; -1 = train on all rows')
    p.add_argument('--ckpt_every', type=int, default=500)
    p.add_argument('--train_dir', default=os.environ.get('SM_CHANNEL_TRAIN', '/opt/ml/input/data/train'))
    p.add_argument('--model_dir', default=os.environ.get('SM_MODEL_DIR', '/opt/ml/model'))
    p.add_argument('--ckpt_dir', default='/opt/ml/checkpoints')
    return p.parse_args()


def read_jsonl(path):
    with open(path) as f:
        return [json.loads(l) for l in f]


class Classifier(nn.Module):
    """Truncated decoder + LoRA; masked mean pooling at several depths, LayerNorm per depth, learned mix, linear head."""

    def __init__(self, a, n_cls):
        super().__init__()
        base = AutoModelForCausalLM.from_pretrained(a.model_name, torch_dtype=torch.bfloat16, attn_implementation='sdpa')
        if a.n_layers:
            base.model.layers = base.model.layers[: a.n_layers]; base.config.num_hidden_layers = a.n_layers
        trunk = base.model; del base  # drop lm_head: no vocabulary logits are needed
        trunk.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant': False}); trunk.enable_input_require_grads()
        cfg = LoraConfig(r=a.lora_r, lora_alpha=a.lora_alpha, lora_dropout=0.05, bias='none',
                         target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj'])
        self.trunk = get_peft_model(trunk, cfg)
        self.pool_layers = [int(x) for x in a.pool_layers.split(',')]
        h = trunk.config.hidden_size
        self.norms = nn.ModuleList([nn.LayerNorm(h) for _ in self.pool_layers])
        self.mix = nn.Parameter(torch.zeros(len(self.pool_layers)))
        self.drop = nn.Dropout(0.1)
        self.fc = nn.Linear(h, n_cls)

    def head_state(self):
        return {k: v for k, v in self.state_dict().items() if not k.startswith('trunk.')}

    def forward(self, ids, att):
        out = self.trunk(input_ids=ids, attention_mask=att, output_hidden_states=True, use_cache=False)
        m = att.unsqueeze(-1).float()
        feats = []
        for norm, li in zip(self.norms, self.pool_layers):
            hs = out.hidden_states[li].float()
            feats.append(norm((hs * m).sum(1) / m.sum(1).clamp(min=1.0)))
        w = torch.softmax(self.mix, 0)
        z = sum(wi * f for wi, f in zip(w, feats))
        return self.fc(self.drop(z))


def encode(tok, rows, a):
    return [tok.encode(str(r['text'])[: a.max_chars], add_special_tokens=False)[: a.max_len] for r in rows]


def collate(batch, pad_id):
    L = max(len(x[0]) for x in batch)
    ids = torch.full((len(batch), L), pad_id); att = torch.zeros((len(batch), L), dtype=torch.long)
    for i, (t, _) in enumerate(batch):
        ids[i, : len(t)] = torch.tensor(t); att[i, : len(t)] = 1
    return ids, att, torch.tensor([y for _, y in batch])


def class_weights(labels, n_cls):
    cnt = np.bincount(labels, minlength=n_cls).astype(np.float64)
    w = cnt.sum() / (n_cls * np.maximum(cnt, 1))
    return torch.tensor(w, dtype=torch.float32)


def run_stage(model, data, a, epochs, lr, tag, device, n_cls, max_steps=0, ckpt=None):
    """One stage: AdamW (LoRA lr, head lr), cosine schedule, class-balanced CE. Optional resumable checkpoints."""
    ds = list(zip(data['ids'], data['y']))
    dl = DataLoader(ds, batch_size=a.batch_size, shuffle=True, drop_last=True, collate_fn=lambda b: collate(b, data['pad']))
    total = int(len(dl) * epochs) // a.grad_accum
    if max_steps: total = min(total, max_steps)
    lora = [p for n, p in model.named_parameters() if p.requires_grad and n.startswith('trunk.')]
    head = [p for n, p in model.named_parameters() if p.requires_grad and not n.startswith('trunk.')]
    opt = torch.optim.AdamW([{'params': lora, 'lr': lr}, {'params': head, 'lr': a.head_lr}], weight_decay=0.01, betas=(0.9, 0.99))
    sch = get_cosine_schedule_with_warmup(opt, int(0.03 * total), total)
    cw = class_weights(np.array(data['y']), n_cls).to(device)
    step = 0
    if ckpt and os.path.exists(os.path.join(ckpt, 'state.pt')):
        st = torch.load(os.path.join(ckpt, 'state.pt'), map_location='cpu')
        set_peft_model_state_dict(model.trunk, st['lora']); model.load_state_dict(st['head'], strict=False)
        opt.load_state_dict(st['opt']); sch.load_state_dict(st['sch']); step = st['step']
        print(f'[{tag}] resumed from checkpoint at step {step}', flush=True)
    print(f'[{tag}] rows {len(ds)} steps {total} lr {lr:.1e}', flush=True)
    model.train(); t0, run, micro = time.time(), 0.0, 0
    while step < total:
        for ids, att, y in dl:
            with torch.autocast(DEV, dtype=torch.bfloat16):
                logits = model(ids.to(device), att.to(device))
            loss = F.cross_entropy(logits.float(), y.to(device), weight=cw, label_smoothing=a.label_smoothing)
            (loss / a.grad_accum).backward(); run += loss.item(); micro += 1
            if micro % a.grad_accum: continue
            torch.nn.utils.clip_grad_norm_(lora + head, 1.0); opt.step(); sch.step(); opt.zero_grad(set_to_none=True); step += 1
            if step % 50 == 0:
                print(f'[{tag}] step {step}/{total} loss {run / (50 * a.grad_accum):.4f} {(time.time() - t0) / 50:.2f}s/step', flush=True)
                run, t0 = 0.0, time.time()
            if ckpt and step % a.ckpt_every == 0:
                os.makedirs(ckpt, exist_ok=True)
                torch.save({'lora': get_peft_model_state_dict(model.trunk), 'head': model.head_state(), 'opt': opt.state_dict(),
                            'sch': sch.state_dict(), 'step': step}, os.path.join(ckpt, 'state.pt'))
            if step >= total: break


@torch.no_grad()
def predict(model, ids_list, pad, device, bs=32):
    model.eval(); out = []
    order = np.argsort([-len(x) for x in ids_list])
    for s in range(0, len(order), bs):
        idx = order[s: s + bs]
        ids, att, _ = collate([(ids_list[i], 0) for i in idx], pad)
        with torch.autocast(DEV, dtype=torch.bfloat16):
            out.append((idx, model(ids.to(device), att.to(device)).float().cpu().numpy()))
    res = np.zeros((len(ids_list), out[0][1].shape[1]), dtype=np.float32)
    for idx, lg in out: res[idx] = lg
    model.train(); return res


def testlike_ba(y, logits, prompts, k=2, reps=50, seed=0):
    """Balanced accuracy on random k-per-prompt subsamples: the hidden test has 1-3 passages per prompt."""
    rng = np.random.default_rng(seed); prompts = np.array(prompts); out = []
    groups = [np.where(prompts == p)[0] for p in np.unique(prompts)]
    for _ in range(reps):
        idx = np.concatenate([rng.choice(g, size=min(k, len(g)), replace=False) for g in groups])
        out.append(balanced_accuracy_score(y[idx], logits[idx].argmax(1)))
    return float(np.mean(out))


def main():
    a = parse(); random.seed(42); np.random.seed(42); torch.manual_seed(42)
    device = DEV
    meta = json.load(open(os.path.join(a.train_dir, 'meta.json'))); classes = meta['classes']; n_cls = len(classes)
    tok = AutoTokenizer.from_pretrained(a.model_name)
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    model = Classifier(a, n_cls).to(device)
    model.trunk.print_trainable_parameters()

    s1_done = os.path.join(a.ckpt_dir, 'stage1_final.pt')
    if os.path.exists(s1_done):
        st = torch.load(s1_done, map_location='cpu'); print('stage 1 already finished (checkpoint found)', flush=True)
    else:
        pool = read_jsonl(os.path.join(a.train_dir, 'pool.jsonl'))
        data = {'ids': encode(tok, pool, a), 'y': [r['label'] for r in pool], 'pad': pad}; del pool
        if a.stage1_epochs > 0:
            run_stage(model, data, a, a.stage1_epochs, a.lr, 'stage1', device, n_cls, a.stage1_max_steps, ckpt=os.path.join(a.ckpt_dir, 'stage1'))
        del data
        st = {'lora': {k: v.detach().cpu().clone() for k, v in get_peft_model_state_dict(model.trunk).items()},
              'head': {k: v.detach().cpu().clone() for k, v in model.head_state().items()}}
        os.makedirs(a.ckpt_dir, exist_ok=True); torch.save(st, s1_done)

    off = read_jsonl(os.path.join(a.train_dir, 'official.jsonl'))
    ids_off = encode(tok, off, a); y_off = np.array([r['label'] for r in off]); fold = np.array([r['fold'] for r in off])
    prompts = [r['prompt_id'] for r in off]
    oof = np.zeros((len(off), n_cls), dtype=np.float32); report = {}
    for k in [int(x) for x in a.folds.split(',')]:
        set_peft_model_state_dict(model.trunk, st['lora']); model.load_state_dict(st['head'], strict=False)
        tr = np.where(fold != k)[0]
        if k >= 0:  # zero-shot score of the stage-1 model on this fold, before any official rows
            report[f'fold{k}_stage1_ba'] = balanced_accuracy_score(y_off[fold == k], predict(model, [ids_off[i] for i in np.where(fold == k)[0]], pad, device).argmax(1))
        if a.stage2_epochs > 0:
            run_stage(model, {'ids': [ids_off[i] for i in tr], 'y': y_off[tr].tolist(), 'pad': pad}, a, a.stage2_epochs, a.stage2_lr, f'stage2-f{k}', device, n_cls)
        out = os.path.join(a.model_dir, f'stage2_fold{k}'); model.trunk.save_pretrained(out); torch.save(model.head_state(), os.path.join(out, 'head.pt'))
        if k >= 0:
            va = np.where(fold == k)[0]; oof[va] = predict(model, [ids_off[i] for i in va], pad, device)
            report[f'fold{k}_ba'] = balanced_accuracy_score(y_off[va], oof[va].argmax(1))
            print(f'fold {k}: stage1 {report[f"fold{k}_stage1_ba"]:.4f} -> stage2 {report[f"fold{k}_ba"]:.4f}', flush=True)
    done = np.isin(fold, [int(x) for x in a.folds.split(',') if int(x) >= 0])
    if done.any():
        report['oof_ba'] = balanced_accuracy_score(y_off[done], oof[done].argmax(1))
        report['oof_ba_testlike_k2'] = testlike_ba(y_off[done], oof[done], np.array(prompts)[done])
        print('OOF', json.dumps(report), flush=True)
    np.save(os.path.join(a.model_dir, 'oof_logits.npy'), oof)
    json.dump({'report': report, 'args': vars(a)}, open(os.path.join(a.model_dir, 'oof_report.json'), 'w'), indent=1)
    json.dump(meta, open(os.path.join(a.model_dir, 'meta.json'), 'w'))
    tok.save_pretrained(a.model_dir)


if __name__ == '__main__':
    main()

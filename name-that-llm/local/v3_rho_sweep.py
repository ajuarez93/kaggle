"""RHO SWEEP of v3 (open-pool TF-IDF + SGD) out-of-fold decision scores on the official rows, using the same folds as the v6 classifier
(local/data_cls/official.jsonl, field `fold`). Used to fit the v6 + v3 blend weights. Output: v3_oof_probs.npy (n_official x 18)."""
import json, time, numpy as np, pandas as pd
from scipy.sparse import hstack, vstack
from sklearn.feature_extraction.text import HashingVectorizer, TfidfTransformer
from sklearn.linear_model import SGDClassifier
D = '/Volumes/PortableSSD/dev/kaggle-data/'
off = [json.loads(l) for l in open('data_cls/official.jsonl')]
classes = json.load(open('data_cls/meta.json'))['classes']
train = pd.read_csv(D + 'name-that-llm/train.csv'); cls2id = {c: i for i, c in enumerate(sorted(train['model'].unique()))}
assert sorted(cls2id, key=cls2id.get) == sorted(train['model'].unique())
tr = train.set_index('id').loc[[r['id'] for r in off]].reset_index()
y = tr['model'].map(cls2id).values; folds = np.array([r['fold'] for r in off])
softmax = lambda z, t=1.0: (lambda e: e / e.sum(1, keepdims=True))(np.exp(z / t - (z / t).max(1, keepdims=True)))
pool = pd.read_parquet(D + 'name-that-llm-open-pool/ntl_open_pool.parquet', columns=['text', 'model', 'w'])
pool = pool[pool['model'].isin(cls2id)].dropna(subset=['text']).reset_index(drop=True)
pool = pool[~pool['text'].isin(set(train['text']))].reset_index(drop=True)
rng = np.random.default_rng(42); parts = []
for m, g in pool.groupby('model'):
    k = min(10_000, len(g)); pr = g['w'].clip(lower=0.05).values; pr = pr / pr.sum()
    parts.append(g.iloc[rng.choice(len(g), size=k, replace=False, p=pr)])
pool = pd.concat(parts, ignore_index=True)
char_vec = HashingVectorizer(analyzer='char_wb', ngram_range=(2, 4), n_features=2**19, alternate_sign=False, norm=None, dtype=np.float32)
word_vec = HashingVectorizer(analyzer='word', ngram_range=(1, 2), lowercase=False, token_pattern=r'(?u)\b\w+\b|[^\w\s]',
                             n_features=2**18, alternate_sign=False, norm=None, dtype=np.float32)
raw = lambda s: hstack([char_vec.transform(s), word_vec.transform(s)]).tocsr()
R_pool, R_tr = raw(pool['text']), raw(tr['text'])
tfidf = TfidfTransformer(sublinear_tf=True).fit(vstack([R_pool, R_tr]))
X_pool, X_tr = tfidf.transform(R_pool), tfidf.transform(R_tr)
y_pool = pool['model'].map(cls2id).values; w_pool = pool['w'].clip(lower=0.05).values.astype(np.float32)
import sys
def share_weights(yp, wp, yo, n, rho):
    """Per class: external rows share total weight rho, official rows 1-rho; each origin normalised within itself."""
    wf = np.zeros(len(yp) + len(yo), dtype=np.float32)
    for k in range(n):
        mp = yp == k; mo = yo == k
        if mp.any(): wf[:len(yp)][mp] = wp[mp] / wp[mp].sum() * rho
        if mo.any(): wf[len(yp):][mo] = (1 - rho) / mo.sum()
    return wf * (len(yp) + len(yo)) / n / max(1e-9, 1.0)
from sklearn.metrics import balanced_accuracy_score as _ba
results = {}
for rho in (0.95, 0.9, 0.8, 0.65):
    oof = np.zeros((len(off), len(classes)), dtype=np.float32)
    for k in sorted(set(folds)):
        t0 = time.time(); tri, tei = folds != k, folds == k
        Xf = vstack([X_pool, X_tr[tri]]).tocsr(); yf = np.concatenate([y_pool, y[tri]])
        wf = share_weights(y_pool, w_pool, y[tri], len(classes), rho)
        clf = SGDClassifier(loss='log_loss', alpha=2e-6, penalty='l2', max_iter=25, tol=1e-4, n_jobs=-1, random_state=42, average=True).fit(Xf, yf, sample_weight=wf)
        oof[tei] = softmax(clf.decision_function(X_tr[tei]), 0.5)
        print('rho', rho, 'fold', k, f'{time.time()-t0:.0f}s', flush=True)
    results[rho] = float(_ba(y, oof.argmax(1))); print('RESULT rho', rho, 'OOF balanced accuracy', round(results[rho], 4), '(baseline 5x official weight: 0.5053)', flush=True)
    np.save(f'v3_oof_probs_rho{rho}.npy', oof)

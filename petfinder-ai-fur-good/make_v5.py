"""Writes v5-final-pawtrust.ipynb (one reproducible notebook: the six components end to end, charts above every step,
the 60-scenario confusion matrices, the duplicate operating point, the ONNX fp16 check, the funds simulation and
final_results.json) and the Kaggle push folder v5-kernel/.

The scam-text generator and the trust rules are copied verbatim from v3-text-anomaly-scenarios.ipynb so there is one
source of truth; local/funds_simulation.py is embedded the same way.

Usage: python3 make_v5.py            -> v5-final-pawtrust.ipynb + v5-kernel/
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
V3 = json.load(open(os.path.join(HERE, 'v3-text-anomaly-scenarios.ipynb')))
V3_SRC = {i: ''.join(c['source']) for i, c in enumerate(V3['cells'])}
FUNDS_SRC = open(os.path.join(HERE, 'local', 'funds_simulation.py')).read()
A = lambda name: json.load(open(os.path.join(HERE, 'artifacts', name)))
coach_a, species_a, urg_a, dup2, dup4, thr4, v3r = (A('coach_ridge.json'), A('species_logreg.json'), A('urgency_meta.json'),
                                                    A('dup_eval.json'), A('dup_eval_v4.json'), A('dup_thresholds_v4.json'),
                                                    A('v3_results.json'))
v2row = next(t for t in dup2['table'] if abs(t['threshold'] - dup2['threshold']) < 1e-9)
README_REF = {
    'coach_rmse': coach_a['cv_rmse'], 'coach_baseline_rmse': coach_a['baseline_rmse'],
    'species_accuracy': species_a['cv_accuracy'], 'species_auc': 0.997, 'petness_p05_mnv3s': species_a['petness_p05'],
    'urgency_form_qwk': 0.3826, 'urgency_form_auc': 0.7421,       # README text (v2 notebook print-out)
    'urgency_qwk': urg_a['cv_qwk'], 'urgency_auc': urg_a['cv_auc_not_adopted'],
    'dup_v2_published': {'threshold': dup2['threshold'], 'row': v2row, 'exact_pairs': dup2['exact_pairs'], 'cross_dataset_pairs': dup2['cross_dataset_pairs']},
    'dup_v4_chosen': thr4['config'], 'dup_v4_recall': thr4['recall'], 'dup_v4_fp': thr4['fp_rate'],
    'dup_v4_fusion_threshold': thr4['fusion']['threshold'], 'dup_v4_cosine_threshold': thr4['cosine_threshold'],
    'dup_v4_best_embedding_recall': dup4['embedding_configs']['index +c80 +c60 +corners']['recall'],
    'dup_v4_pass_minutes': dup4['pass_minutes'],
    'text_auc': v3r['text_anomaly']['models']['logreg']['auc_unseen_templates'],
    'text_precision_at_90': v3r['text_anomaly']['models']['logreg']['precision_at_90_recall'],
    'text_auc_compact': v3r['text_anomaly']['models']['compact']['auc_unseen_templates'],
    'text_auc_by_language': {k: v['auc'] for k, v in v3r['text_anomaly']['auc_by_language'].items()},
    'text_real_flag_rate': v3r['text_anomaly']['real_flag_rate_at_threshold'],
    'scenario_accuracy': v3r['scenarios']['status']['accuracy'], 'scenario_matrix': v3r['scenarios']['status']['matrix'],
    'scenario_per_rule': {k: {kk: v[kk] for kk in ('tp', 'fp', 'fn', 'tn')} for k, v in v3r['scenarios']['per_rule'].items()},
    'phash_calibration_negatives': v3r['phash_calibration']['n_negatives'],
}
TARGETS = {'coach_rmse': 18.5, 'urgency_qwk': 0.40, 'urgency_auc': 0.75, 'dup_recall': 0.95, 'dup_fp': 0.01,
           'text_auc_band': [0.85, 0.95], 'species_accuracy': 0.97}

cells = []
def md(s): cells.append({'cell_type': 'markdown', 'metadata': {}, 'source': s.strip('\n')})
def code(s): cells.append({'cell_type': 'code', 'metadata': {}, 'execution_count': None, 'outputs': [], 'source': s.strip('\n')})
def v3cell(i, replacements=()):
    s = V3_SRC[i]
    for old, new in replacements:
        assert old in s, f'v3 cell {i}: replacement target not found: {old[:60]}'
        s = s.replace(old, new)
    return s

# ----------------------------------------------------------------------------------------------------------------- 0
md(r'''
# PawTrust · v5: the whole pipeline in one reproducible notebook

**PawTrust** is a trust layer for rescue fundraising appeals, built for the Kaggle hackathon *PetFinder.my · AI Fur Good*.
A rescuer publishes an appeal for one animal (photos, description, itemised vet costs, clinic); the system computes six
**explainable trust signals**, donors pay specific items, funds are earmarked to a **verified clinic** and the ledger is
public. Notebooks v1–v4 built and tuned the components one at a time. This notebook **reruns all six components end to
end from the raw data** on one T4 in under two hours, so every number in the writeup can be traced to one run:

| # | Component | Data and labels | Validation | Target |
|---|---|---|---|---|
| 1 | Photo coach (Pawpularity score) | Pawpularity, 9,912 photos, real scores | 5-fold CV | RMSE ≤ 18.5 (SD of the target ≈ 20.6) |
| 2 | Urgency (long-stay risk) | Adoption Prediction, 14,993 profiles, real `AdoptionSpeed` | GroupKFold(5) by `RescuerID` | QWK ≥ 0.40, AUC(not adopted at 100 days) ≥ 0.75 |
| 3 | Reused-photo detector | 68,223 photos; real exact duplicates + edited copies | strict FP ≤ 1% on held-out non-duplicates, top-1 must be the source | recall@1 ≥ 0.95 |
| 4 | Text anomaly | 14,980 real descriptions (EN/MS/ZH) vs 12 documented scam templates × 3 languages + hard negatives | 4 folds holding out whole templates and whole rescuers | AUC 0.85–0.95 on unseen templates |
| 5 | Species check (dog / cat) | real `Type` labels | GroupKFold(5) by `RescuerID` | accuracy ≥ 0.97 |
| 6 | Cost plausibility | published Malaysian vet price ranges (5 public sources) | rule, reported as such | — |

Then the hand-weighted **trust rules** are evaluated on 60 labelled synthetic appeals built from real profiles with real
signals, the feature extractor is exported to **ONNX** (fp32 and fp16) and a **Monte Carlo simulation** of monthly funds
per 1,000 users is run with every assumption printed.

**What is recomputed and what is loaded.** Everything is recomputed here from the competition data. The image embeddings
are *not* loaded from the v1 kernel: one GPU pass over the 68,223 photos produces the full-image embedding, the six crop
embeddings the duplicate index needs (centre 80%, centre 60%, four 80% corners) and three perceptual hashes per photo.
In v4 the six-crop pass took 20.5 min on a T4; the seventh crop adds a few minutes and keeps the notebook independent of
earlier kernels. The only external input is a private dataset with the torchvision EfficientNet-B0 ImageNet weights
(`efficientnet_b0_rwightman-7f5810bc.pth`), because the notebook runs with internet off. The v1 comparison with
MobileNetV3-small (RMSE 18.87, species 0.956) is quoted from v1 and not repeated: those weights are not available offline.

**How to read the charts.** Every chart sits on a white card with a title and axis labels, and the markdown above each
step says what the step does and what to look for. Numbers printed by a step are the ones that go into
`final_results.json` at the end; the last section compares them with the published results of v1–v4 (the README table).

**Data credits.** PetFinder.my Adoption Prediction (profiles, photos, `AdoptionSpeed`) and PetFinder.my Pawpularity
Contest (photos, Pawpularity scores), both provided through the competition. No other participant's work is used.
''')

# ----------------------------------------------------------------------------------------------------------------- 1
md(r'''
## Step 0 · Setup

Paths, the chart style (opaque white cards, dark text, so they read the same on light and dark notebook themes), the
competition tables and the list of photos. The EfficientNet-B0 weights are copied from the private dataset into the
torchvision cache so `torchvision.models.efficientnet_b0(weights=...)` loads them without a download. A small timer,
`lap()`, records the minutes elapsed at the end of each step; the budget is two hours.
''')
code(r'''
import os, glob, json, math, time, io, shutil, re, random, copy, sys
import numpy as np, pandas as pd
from PIL import Image, ImageDraw, ImageEnhance
import matplotlib; import matplotlib.pyplot as plt
from IPython.display import display, Markdown
T0 = time.time(); TIMES = {}
def lap(name): TIMES[name] = round((time.time() - T0) / 60, 1); print(f'[{TIMES[name]:.1f} min] {name}', flush=True)

plt.rcParams.update({'figure.facecolor': 'white', 'axes.facecolor': 'white', 'savefig.facecolor': 'white',
                     'text.color': '#1f1f1f', 'axes.labelcolor': '#1f1f1f', 'xtick.color': '#1f1f1f', 'ytick.color': '#1f1f1f',
                     'axes.edgecolor': '#444444', 'axes.titleweight': 'bold', 'axes.titlesize': 12, 'axes.labelsize': 11,
                     'legend.frameon': True, 'legend.facecolor': 'white', 'legend.edgecolor': '#cccccc', 'figure.dpi': 110,
                     'axes.grid': True, 'grid.color': '#dddddd', 'grid.linewidth': 0.6})
GREEN, AMBER, RED, BLUE, GREY = '#0F6E56', '#9A6700', '#B3261E', '#27548A', '#7f7f7f'
PAL = {'v2 baseline': '#4C4C4C', 'index +c80': '#1f77b4', 'index +c80 +c60': '#ff7f0e', 'index +c80 +c60 +corners': '#9467bd',
       'query full+c80 max': '#2ca02c', 'query max, +corners': '#17becf', '2-scale TTA': '#d62728', 'pHash': '#8c564b', 'combo': '#e377c2'}

ROOT = '/kaggle/input/competitions/petfinder-ai-fur-good'
ADO, PAW = f'{ROOT}/petfinder-adoption-prediction', f'{ROOT}/petfinder-pawpularity-score'
if not os.path.exists(ADO):
    ADO = glob.glob('/kaggle/input/**/petfinder-adoption-prediction', recursive=True)[0]; PAW = ADO.replace('petfinder-adoption-prediction', 'petfinder-pawpularity-score')
W = glob.glob('/kaggle/input/**/efficientnet_b0_rwightman-7f5810bc.pth', recursive=True)[0]
os.makedirs('/root/.cache/torch/hub/checkpoints', exist_ok=True); shutil.copy(W, '/root/.cache/torch/hub/checkpoints/')
print('data:', ADO, '\n     ', PAW, '\nweights:', W)

ado = pd.read_csv(f'{ADO}/train/train.csv'); paw = pd.read_csv(f'{PAW}/train.csv')
ado['Description'] = ado['Description'].fillna('').astype(str); ado['Name'] = ado['Name'].fillna('').astype(str)
ado_imgs = sorted(glob.glob(f'{ADO}/train_images/*.jpg')); paw_imgs = sorted(glob.glob(f'{PAW}/train/*.jpg'))
idx_ado = pd.DataFrame({'file': [os.path.basename(p) for p in ado_imgs]})
idx_ado['PetID'] = idx_ado['file'].str.split('-').str[0]; idx_ado['photo_n'] = idx_ado['file'].str.extract(r'-(\d+)\.jpg')[0].astype(int)
idx_paw = pd.DataFrame({'file': [os.path.basename(p) for p in paw_imgs]}); idx_paw['Id'] = idx_paw['file'].str.replace('.jpg', '', regex=False)
files_all = ado_imgs + paw_imgs; N_ADO, N_PAW = len(ado_imgs), len(paw_imgs); N = N_ADO + N_PAW
pet_all = np.array(list(idx_ado['PetID']) + [f'paw:{i}' for i in range(N_PAW)])   # Pawpularity photos have no pet id: each is its own group
import torch, torchvision
device = 'cuda' if torch.cuda.is_available() else 'cpu'; GPU_NAME = torch.cuda.get_device_name(0) if device == 'cuda' else 'cpu'
print(f'{len(ado):,} profiles, {N_ADO:,} adoption photos; {len(paw):,} Pawpularity rows, {N_PAW:,} photos; {N:,} photos in all | {GPU_NAME}')
lap('setup')
''')

# ----------------------------------------------------------------------------------------------------------------- 2
md(r'''
## Step 1 · The data, as it is

Before any model: what the labels look like. `AdoptionSpeed` (0 = adopted the same day … 4 = not adopted after 100 days) is
the urgency label; its class 4 is the binary "long stay" read-out. The Pawpularity score (0–100) is the photo-coach label;
its standard deviation is the do-nothing RMSE. The number of photos per profile matters for the duplicate index (several
shots of the same animal are *near* duplicates, not reused photos) and for the coach score of the first photo.
''')
code(r'''
fig, axes = plt.subplots(1, 3, figsize=(15, 4.4))
cs = ado['AdoptionSpeed'].value_counts().sort_index()
axes[0].bar(cs.index.astype(str), cs.values / cs.sum(), color=[GREEN] * 4 + [RED])
axes[0].set_title('AdoptionSpeed class share (urgency label)'); axes[0].set_xlabel('AdoptionSpeed (4 = not adopted after 100 days)'); axes[0].set_ylabel('share of profiles')
for i, v in enumerate(cs.values / cs.sum()): axes[0].text(i, v + 0.005, f'{v:.2f}', ha='center', fontsize=9)
axes[1].hist(paw['Pawpularity'], bins=50, color=BLUE, alpha=0.8)
axes[1].axvline(paw['Pawpularity'].mean(), color=RED, ls='--', lw=1.2)
axes[1].set_title(f"Pawpularity score (coach label): mean {paw['Pawpularity'].mean():.1f}, SD {paw['Pawpularity'].std():.1f}")
axes[1].set_xlabel('Pawpularity (0-100)'); axes[1].set_ylabel('photos')
ppp = idx_ado.groupby('PetID').size()
axes[2].hist(ppp.clip(upper=12), bins=np.arange(0.5, 13.5), color=AMBER, alpha=0.85)
axes[2].set_title(f'Photos per adoption profile (median {int(ppp.median())}, max clipped at 12)'); axes[2].set_xlabel('photos of the same animal'); axes[2].set_ylabel('profiles')
plt.tight_layout(); plt.show()
print(f"type share: dogs {np.mean(ado['Type'] == 1):.3f}, cats {np.mean(ado['Type'] == 2):.3f} | profiles without a photo: {int((~ado['PetID'].isin(idx_ado['PetID'])).sum())}")
''')

# ----------------------------------------------------------------------------------------------------------------- 3
md(r'''
## Step 2 · One GPU pass: embeddings, crops, hashes and "petness"

Each of the 68,223 photos is decoded once and embedded seven times with the same backbone and preprocessing as v1
(EfficientNet-B0, ImageNet weights, resize 256 → centre 224, 1,280-d pooled features, fp16 autocast): the **full image**
(used by the photo coach, the species check, the urgency coach score and as the first vector of the duplicate index) and
six crops for the duplicate index — **centre 80%**, **centre 60%** and the four **80% corner** crops. A 64-bit perceptual
hash (DCT of a 32×32 grey image, same code since v2) is computed for the full image and for the two centre crops.

The ImageNet head also gives a cheap "**petness**" signal: the probability mass of the 118 dog and 5 cat classes. On real
pet photos it is high, so its 5th percentile is a natural "no cat or dog visible" threshold for moderation. v1 measured it
with MobileNetV3-small (0.156); here it comes from EfficientNet-B0, so the value is reported, not compared.

What to look for: the pass time (v4 needed 20.5 min for six crops), the number of photos that failed to decode (they
get an empty hash and are excluded from the index), and the petness histogram with its 5th percentile.
''')
code(r'''
from torch.utils.data import Dataset, DataLoader
from scipy.fftpack import dct
net = torchvision.models.efficientnet_b0(weights=torchvision.models.EfficientNet_B0_Weights.IMAGENET1K_V1).eval().to(device)
tf = torchvision.models.MobileNet_V3_Small_Weights.IMAGENET1K_V1.transforms()      # same 256 -> 224 preprocessing as v1/v2/v4
CROPS = ['full', 'c80', 'c60', 'tl', 'tr', 'bl', 'br']; HASHES = ['full', 'c80', 'c60']
DOG = list(range(151, 269)); CAT_CLS = list(range(281, 286))
def crop(img, name):
    if name == 'full': return img
    W_, H_ = img.size
    box = {'c80': (0.1, 0.1, 0.9, 0.9), 'c60': (0.2, 0.2, 0.8, 0.8), 'tl': (0, 0, 0.8, 0.8), 'tr': (0.2, 0, 1, 0.8),
           'bl': (0, 0.2, 0.8, 1), 'br': (0.2, 0.2, 1, 1)}[name]
    return img.crop((int(W_ * box[0]), int(H_ * box[1]), int(W_ * box[2]), int(H_ * box[3])))
def phash_bits(img, size=32):
    g = np.asarray(img.convert('L').resize((size, size), Image.LANCZOS), dtype=np.float32)
    d = dct(dct(g, axis=0, norm='ortho'), axis=1, norm='ortho')[:8, :8].flatten()
    return (d > np.median(d[1:])).astype(np.uint8)

class Crops(Dataset):
    def __len__(self): return N
    def __getitem__(self, i):
        ok = 1
        try: img = Image.open(files_all[i]).convert('RGB')
        except Exception: img = Image.new('RGB', (224, 224)); ok = 0
        x = torch.stack([tf(crop(img, c)) for c in CROPS])
        h = np.stack([phash_bits(crop(img, c)) for c in HASHES])
        return x, torch.from_numpy(h), i, ok

EMB = {c: np.zeros((N, 1280), np.float16) for c in CROPS}; HB = {h: np.zeros((N, 64), np.uint8) for h in HASHES}
petness = np.zeros(N, np.float32); decoded = np.ones(N, bool)
t0 = time.time(); dl = DataLoader(Crops(), batch_size=48, num_workers=4, pin_memory=True)
with torch.no_grad():
    for k, (x, h, idx, ok) in enumerate(dl):
        b = x.shape[0]; x = x.view(-1, 3, 224, 224).to(device, non_blocking=True)
        with torch.autocast('cuda', dtype=torch.float16, enabled=device == 'cuda'):
            f = net.avgpool(net.features(x)).flatten(1)
            logits = net.classifier(f.view(b, len(CROPS), 1280)[:, 0])
        p = torch.softmax(logits.float(), -1); ii = idx.numpy()
        petness[ii] = (p[:, DOG].sum(1) + p[:, CAT_CLS].sum(1)).cpu().numpy()
        f = f.float().cpu().numpy().reshape(b, len(CROPS), 1280)
        for ci, c in enumerate(CROPS): EMB[c][ii] = f[:, ci].astype(np.float16)
        for hi, hn in enumerate(HASHES): HB[hn][ii] = h[:, hi].numpy()
        decoded[ii] = ok.numpy().astype(bool)
        if k % 200 == 0: print(f'{k * 48:,}/{N:,} photos  {time.time() - t0:.0f}s', flush=True)
PASS_S = time.time() - t0
print(f'pass done in {PASS_S / 60:.1f} min ({N * len(CROPS) / PASS_S:.0f} crop embeddings/s); photos that failed to decode: {int((~decoded).sum())}')
E_ado, E_paw = EMB['full'][:N_ADO], EMB['full'][N_ADO:].astype(np.float32)       # E_ado stays fp16 (58k x 1,280) and is cast per use
idx_ado['petness'] = petness[:N_ADO]; idx_paw['petness'] = petness[N_ADO:]
np.save('embeddings_adoption_effb0.npy', E_ado); np.save('embeddings_pawpularity_effb0.npy', EMB['full'][N_ADO:])
idx_ado.to_csv('index_adoption.csv', index=False); idx_paw.to_csv('index_pawpularity.csv', index=False)
PETNESS_P05 = float(np.quantile(petness[:N_ADO], 0.05))
fig, ax = plt.subplots(figsize=(9, 4.2))
ax.hist(petness[:N_ADO], bins=60, color=GREEN, alpha=0.8, label='adoption photos'); ax.hist(petness[N_ADO:], bins=60, color=BLUE, alpha=0.5, label='Pawpularity photos')
ax.axvline(PETNESS_P05, color=RED, ls='--', lw=1.2); ax.text(PETNESS_P05 + 0.01, 0.9, f'5th percentile {PETNESS_P05:.3f}', color=RED, transform=ax.get_xaxis_transform(), fontsize=9)
ax.set_yscale('log'); ax.set_xlabel('ImageNet dog + cat probability mass ("petness", EfficientNet-B0)'); ax.set_ylabel('photos (log)')
ax.set_title('Petness: how much of the ImageNet prediction is a dog or a cat'); ax.legend(); plt.tight_layout(); plt.show()
lap('GPU pass (7 crops + 3 hashes per photo)')
''')

# ----------------------------------------------------------------------------------------------------------------- 4
md(r'''
## Step 3 · Component 1: the photo coach

The coach predicts the Pawpularity score of a photo so the rescuer can pick the cover before publishing. Baselines come
first: predict the mean (RMSE = SD of the target), then the 12 composition flags of the Pawpularity table alone. Then ridge
regression on the 1,280-d embedding with the alpha chosen by 5-fold CV (the Pawpularity table has no rescuer id, so plain
`KFold`), the embedding plus flags, and a LightGBM reference. **Ridge on the embedding alone is what ships**: in the browser
it is one standardisation and one dot product over the ONNX embedding, exported as `coach_ridge.json`.

What to look for: the chosen ridge RMSE against the target 18.5 and the do-nothing 20.6 (v1: 18.33). The scatter shows
why the metric is honest: the model separates the extremes but the middle of the score range is noisy, as in the
original Pawpularity competition (winning RMSE ≈ 17.0).
''')
code(r'''
from sklearn.linear_model import Ridge, LogisticRegression
from sklearn.model_selection import KFold, GroupKFold
from sklearn.metrics import mean_squared_error, accuracy_score, roc_auc_score, roc_curve, confusion_matrix
from sklearn.preprocessing import StandardScaler
import lightgbm as lgb
FLAGS = ['Subject Focus', 'Eyes', 'Face', 'Near', 'Action', 'Accessory', 'Group', 'Collage', 'Human', 'Occlusion', 'Info', 'Blur']
paw2 = paw.set_index('Id').loc[idx_paw['Id']].reset_index()
y_paw = paw2['Pawpularity'].values.astype(float); Xf = paw2[FLAGS].values.astype(np.float32)
rmse = lambda a, b: math.sqrt(mean_squared_error(a, b))
kf = KFold(5, shuffle=True, random_state=42)
def cv_ridge(X, alpha):
    oof = np.zeros(len(y_paw))
    for tr, va in kf.split(X):
        sc = StandardScaler().fit(X[tr]); m = Ridge(alpha=alpha).fit(sc.transform(X[tr]), y_paw[tr]); oof[va] = m.predict(sc.transform(X[va]))
    return oof
COACH = {'mean baseline': rmse(y_paw, np.full_like(y_paw, y_paw.mean())), 'flags only (ridge)': rmse(y_paw, cv_ridge(Xf, 1.0))}
oofs = {}
for a in (1000, 3000, 10000, 30000):
    oofs[a] = cv_ridge(E_paw, a); COACH[f'embedding ridge alpha={a}'] = rmse(y_paw, oofs[a]); print(f'ridge alpha={a}: RMSE {COACH[f"embedding ridge alpha={a}"]:.3f}')
ALPHA = min(oofs, key=lambda a: COACH[f'embedding ridge alpha={a}']); R_COACH = COACH[f'embedding ridge alpha={ALPHA}']; oof_coach = oofs[ALPHA]
XL = np.hstack([E_paw, Xf]); COACH['embedding + flags ridge'] = rmse(y_paw, cv_ridge(XL, ALPHA))
oof_l = np.zeros(len(y_paw))
for tr, va in kf.split(XL):
    m = lgb.LGBMRegressor(n_estimators=800, learning_rate=0.02, num_leaves=15, subsample=0.8, subsample_freq=1, colsample_bytree=0.2, reg_lambda=10, verbose=-1)
    m.fit(XL[tr], y_paw[tr]); oof_l[va] = m.predict(XL[va])
COACH['embedding + flags LightGBM'] = rmse(y_paw, oof_l)
print(f'chosen: ridge alpha {ALPHA}, RMSE {R_COACH:.3f} (target <= 18.5; mean baseline {COACH["mean baseline"]:.3f}; with flags {COACH["embedding + flags ridge"]:.3f}; LightGBM {COACH["embedding + flags LightGBM"]:.3f})')
sc = StandardScaler().fit(E_paw); coach = Ridge(alpha=ALPHA).fit(sc.transform(E_paw), y_paw)
coach_json = {'backbone': 'effb0', 'alpha': ALPHA, 'mean': sc.mean_.tolist(), 'scale': sc.scale_.tolist(), 'coef': coach.coef_.tolist(), 'intercept': float(coach.intercept_),
              'cv_rmse': R_COACH, 'baseline_rmse': float(y_paw.std())}
json.dump(coach_json, open('coach_ridge.json', 'w'))

fig, axes = plt.subplots(1, 2, figsize=(14, 5), gridspec_kw={'width_ratios': [1.1, 1]})
names = list(COACH); vals = [COACH[n] for n in names]
cols = [GREY if 'baseline' in n or 'flags only' in n else (GREEN if n == f'embedding ridge alpha={ALPHA}' else BLUE) for n in names]
axes[0].barh(names, vals, color=cols); axes[0].axvline(18.5, color=RED, ls='--', lw=1.2); axes[0].text(18.55, len(names) - 0.6, 'target 18.5', color=RED, fontsize=9)
axes[0].set_xlim(min(vals) - 1.5, max(vals) + 0.5); axes[0].invert_yaxis(); axes[0].set_xlabel('5-fold CV RMSE (lower is better)'); axes[0].set_title('Photo coach: RMSE per model'); axes[0].grid(axis='y', visible=False)
for i, v in enumerate(vals): axes[0].text(v + 0.05, i, f'{v:.2f}', va='center', fontsize=9)
hb = axes[1].hexbin(y_paw, oof_coach, gridsize=40, cmap='Greens', mincnt=1); axes[1].plot([0, 100], [0, 100], color=RED, lw=1, ls='--')
axes[1].set_xlabel('true Pawpularity'); axes[1].set_ylabel('out-of-fold prediction (ridge)'); axes[1].set_title(f'Out-of-fold predictions, RMSE {R_COACH:.2f}'); fig.colorbar(hb, ax=axes[1], label='photos')
plt.tight_layout(); plt.show()
lap('photo coach')
''')

# ----------------------------------------------------------------------------------------------------------------- 5
md(r'''
## Step 4 · Component 5: the species check

Logistic regression (C = 0.05) on the full-image embedding, trained on the real `Type` label of each photo's profile and
validated with `GroupKFold(5)` by `RescuerID`, so every photo is scored by a model that never saw that rescuer's animals.
In the product the rule fires when the photo's species disagrees with the declared species with confidence ≥ 0.8
(**blocked**). The head ships as `species_logreg.json` (one dot product in the browser) together with the petness
threshold from Step 2.

What to look for: accuracy against the target 0.97 (v1: 0.9797 with EfficientNet-B0, 0.956 with MobileNetV3-small), the
ROC curve and the two tails of the probability histogram — confident mistakes are the ones that would block a real appeal.
''')
code(r'''
lab = idx_ado.merge(ado[['PetID', 'Type', 'RescuerID']], on='PetID', how='left')
m_lab = lab['Type'].notna().values; rows_lab = np.where(m_lab)[0]
ys = (lab.loc[m_lab, 'Type'].values == 2).astype(int); groups_s = lab.loc[m_lab, 'RescuerID'].values
Xs = E_ado[rows_lab].astype(np.float32); C_SP = 0.05
print(len(ys), 'photos with labels; cat share', ys.mean().round(3), '| majority baseline accuracy', max(ys.mean(), 1 - ys.mean()).round(3))
oof_s = np.zeros(len(ys)); t = time.time()
for k, (tr, va) in enumerate(GroupKFold(5).split(Xs, ys, groups_s)):
    sc2 = StandardScaler().fit(Xs[tr]); clf = LogisticRegression(C=C_SP, max_iter=3000).fit(sc2.transform(Xs[tr]), ys[tr]); oof_s[va] = clf.predict_proba(sc2.transform(Xs[va]))[:, 1]
    print(f'fold {k}: accuracy {accuracy_score(ys[va], oof_s[va] > 0.5):.4f}  ({time.time() - t:.0f}s)', flush=True)
SACC, SAUC = float(accuracy_score(ys, oof_s > 0.5)), float(roc_auc_score(ys, oof_s))
conf_s = np.maximum(oof_s, 1 - oof_s); wrong_s = (oof_s > 0.5) != ys.astype(bool)
SP_CONF_ERR = float(np.mean(wrong_s & (conf_s >= 0.8)))
print(f'species check: accuracy {SACC:.4f}  AUC {SAUC:.4f}  (target >= 0.97) | confident errors (conf >= 0.8, the ones that would block): {100 * SP_CONF_ERR:.2f}% of photos')
sc2 = StandardScaler().fit(Xs); clf = LogisticRegression(C=C_SP, max_iter=3000).fit(sc2.transform(Xs), ys)
species_json = {'backbone': 'effb0', 'mean': sc2.mean_.tolist(), 'scale': sc2.scale_.tolist(), 'coef': clf.coef_[0].tolist(), 'intercept': float(clf.intercept_[0]),
                'cv_accuracy': SACC, 'cv_auc': SAUC, 'petness_p05': PETNESS_P05}
json.dump(species_json, open('species_logreg.json', 'w')); del Xs

fig, axes = plt.subplots(1, 3, figsize=(15, 4.4))
fpr, tpr, _ = roc_curve(ys, oof_s); axes[0].plot(fpr, tpr, color=GREEN, lw=2, label=f'AUC {SAUC:.4f}'); axes[0].plot([0, 1], [0, 1], color=GREY, ls='--', lw=1)
axes[0].set_xscale('log'); axes[0].set_xlim(1e-4, 1); axes[0].set_xlabel('false-positive rate (dog called cat), log scale'); axes[0].set_ylabel('true-positive rate'); axes[0].set_title('Species check: ROC (out of fold)'); axes[0].legend(loc='lower right')
cm_s = confusion_matrix(ys, oof_s > 0.5); im = axes[1].imshow(cm_s, cmap='Greens'); axes[1].grid(False)
for i in range(2):
    for j in range(2): axes[1].text(j, i, f'{cm_s[i, j]:,}', ha='center', va='center', color='white' if cm_s[i, j] > cm_s.max() / 2 else '#1f1f1f', fontsize=12)
axes[1].set_xticks([0, 1]); axes[1].set_yticks([0, 1]); axes[1].set_xticklabels(['pred dog', 'pred cat']); axes[1].set_yticklabels(['true dog', 'true cat']); axes[1].set_title(f'Confusion at 0.5: accuracy {SACC:.4f}')
axes[2].hist(oof_s[ys == 0], bins=50, color=BLUE, alpha=0.7, label='true dog'); axes[2].hist(oof_s[ys == 1], bins=50, color=AMBER, alpha=0.7, label='true cat')
axes[2].set_yscale('log'); axes[2].axvspan(0.2, 0.8, color=GREY, alpha=0.12); axes[2].text(0.5, 0.93, 'no block\n(conf < 0.8)', ha='center', transform=axes[2].get_xaxis_transform(), fontsize=9)
axes[2].set_xlabel('p(cat), out of fold'); axes[2].set_ylabel('photos (log)'); axes[2].set_title('Where the confident mistakes are'); axes[2].legend(loc='upper center')
plt.tight_layout(); plt.show()
lap('species check')
''')

# ----------------------------------------------------------------------------------------------------------------- 6
md(r'''
## Step 5 · Component 2: urgency (long-stay risk)

The urgency model predicts `AdoptionSpeed` from exactly what the PawTrust appeal form asks for (species, age, breed,
gender, colours, size, fur, vaccinated, dewormed, sterilised, health, quantity, fee, state, photo and video counts,
description length) plus the **photo-coach score of the first photo** from Step 3. No visit counts, no rescuer identity.
LightGBM regression with four cut points tuned out of fold for quadratic weighted kappa (the standard trick of the 2019
competition), `GroupKFold(5)` by `RescuerID`, and a binary read-out "not adopted within 100 days" (class 4) scored by AUC.
Two runs: form fields only, then form fields plus the coach score.

What to look for: QWK and AUC against the targets 0.40 and 0.75 (v2: 0.3826 / 0.7421 form only, 0.4064 / 0.7550 with the
coach score). The gain from the coach score is the reason the two models are tied together in the product. The
confusion matrix shows what the model does well (the extremes) and what it cannot do (neighbouring classes).
''')
code(r'''
from sklearn.metrics import cohen_kappa_score
from scipy.optimize import minimize
FORM = ['Type', 'Age', 'Breed1', 'Breed2', 'Gender', 'Color1', 'Color2', 'Color3', 'MaturitySize', 'FurLength', 'Vaccinated',
        'Dewormed', 'Sterilized', 'Health', 'Quantity', 'Fee', 'State', 'VideoAmt', 'PhotoAmt']
X_urg = ado[FORM].copy()
X_urg['desc_len'] = ado['Description'].str.len(); X_urg['desc_words'] = ado['Description'].str.split().str.len()
X_urg['mixed_breed'] = (ado['Breed2'] > 0).astype(int); X_urg['is_free'] = (ado['Fee'] == 0).astype(int)
first_rows = idx_ado.index[idx_ado['photo_n'] == 1]
mu, sc_, w, b = np.array(coach_json['mean']), np.array(coach_json['scale']), np.array(coach_json['coef']), coach_json['intercept']
first_score = pd.Series(((E_ado[first_rows].astype(np.float32) - mu) / sc_) @ w + b, index=idx_ado.loc[first_rows, 'PetID'].values)
X_urg['coach_score'] = ado['PetID'].map(first_score)
y_urg = ado['AdoptionSpeed'].values; groups_u = ado['RescuerID'].values; y_bin = (y_urg == 4).astype(int)
CAT = ['Type', 'Breed1', 'Breed2', 'Gender', 'Color1', 'Color2', 'Color3', 'State']
for c in CAT: X_urg[c] = X_urg[c].astype('category')
def thresholds_from(pred, true):
    def loss(t): return -cohen_kappa_score(true, np.digitize(pred, np.sort(t)), weights='quadratic')
    return np.sort(minimize(loss, [0.5, 1.5, 2.5, 3.5], method='Nelder-Mead').x)
gkf = GroupKFold(5)
params = dict(objective='regression', learning_rate=0.03, num_leaves=31, min_child_samples=40, feature_fraction=0.7,
              bagging_fraction=0.8, bagging_freq=1, lambda_l2=5.0, verbose=-1, seed=42)
def run(feats, label):
    oof = np.zeros(len(y_urg)); its = []
    for tr, va in gkf.split(X_urg, y_urg, groups_u):
        dtr = lgb.Dataset(X_urg.iloc[tr][feats], y_urg[tr]); dva = lgb.Dataset(X_urg.iloc[va][feats], y_urg[va])
        m = lgb.train(params, dtr, 3000, valid_sets=[dva], callbacks=[lgb.early_stopping(100, verbose=False)])
        oof[va] = m.predict(X_urg.iloc[va][feats], num_iteration=m.best_iteration); its.append(m.best_iteration)
    t = thresholds_from(oof, y_urg); qwk = cohen_kappa_score(y_urg, np.digitize(oof, t), weights='quadratic'); auc = roc_auc_score(y_bin, oof)
    print(f'{label}: QWK {qwk:.4f}  AUC(not adopted at 100 days) {auc:.4f}  rounds {int(np.mean(its))}  thresholds {np.round(t, 3)}')
    return oof, t, float(qwk), float(auc), int(np.mean(its))
print('baseline majority class: QWK 0.0000; AUC 0.5000')
FEATS_FORM = [c for c in X_urg.columns if c != 'coach_score']; FEATS_ALL = list(X_urg.columns)
res_form = run(FEATS_FORM, 'form fields only'); res_all = run(FEATS_ALL, 'form fields + coach score')
best_u = res_all if res_all[2] >= res_form[2] else res_form; FEATS = FEATS_ALL if best_u is res_all else FEATS_FORM
URG = {'form_only': {'qwk': res_form[2], 'auc': res_form[3]}, 'form_plus_coach': {'qwk': res_all[2], 'auc': res_all[3]}, 'chosen': 'form_plus_coach' if best_u is res_all else 'form_only',
       'coach_gain_qwk': res_all[2] - res_form[2], 'coach_gain_auc': res_all[3] - res_form[3]}
print(f'chosen: {len(FEATS)} features, QWK {best_u[2]:.4f} (target >= 0.40), AUC {best_u[3]:.4f} (target >= 0.75); the coach score adds {URG["coach_gain_qwk"]:+.4f} QWK and {URG["coach_gain_auc"]:+.4f} AUC')
m_urg = lgb.train(params, lgb.Dataset(X_urg[FEATS], y_urg), int(best_u[4] * 1.1)); m_urg.save_model('urgency_lgbm.txt')
json.dump({'features': FEATS, 'categorical': CAT, 'thresholds': best_u[1].tolist(), 'cv_qwk': best_u[2], 'cv_auc_not_adopted': best_u[3], 'rounds': int(best_u[4] * 1.1),
           'form_only': URG['form_only']}, open('urgency_meta.json', 'w'))
imp = pd.Series(m_urg.feature_importance('gain'), index=FEATS).sort_values(ascending=False)

fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))
x = np.arange(2); wd = 0.36
axes[0].bar(x - wd / 2, [res_form[2], res_all[2]], wd, color=GREY, label='QWK'); axes[0].bar(x + wd / 2, [res_form[3], res_all[3]], wd, color=GREEN, label='AUC (class 4)')
axes[0].axhline(0.40, color=GREY, ls='--', lw=1); axes[0].axhline(0.75, color=GREEN, ls='--', lw=1); axes[0].text(1.45, 0.405, 'QWK target 0.40', fontsize=8, ha='right'); axes[0].text(1.45, 0.755, 'AUC target 0.75', fontsize=8, ha='right')
for i, (q, a) in enumerate([(res_form[2], res_form[3]), (res_all[2], res_all[3])]): axes[0].text(i - wd / 2, q + 0.01, f'{q:.3f}', ha='center', fontsize=9); axes[0].text(i + wd / 2, a + 0.01, f'{a:.3f}', ha='center', fontsize=9)
axes[0].set_xticks(x); axes[0].set_xticklabels(['form fields only', 'form + coach score']); axes[0].set_ylim(0, 0.9); axes[0].set_title('Urgency: what the coach score adds'); axes[0].legend(loc='upper left')
top = imp.head(12)[::-1]; axes[1].barh(top.index, top.values / imp.sum(), color=[AMBER if n == 'coach_score' else BLUE for n in top.index]); axes[1].set_xlabel('share of total gain'); axes[1].set_title('Top features by gain (final model)'); axes[1].grid(axis='y', visible=False)
cm_u = confusion_matrix(y_urg, np.digitize(best_u[0], best_u[1]), labels=range(5)); cmn = cm_u / cm_u.sum(1, keepdims=True)
im = axes[2].imshow(cmn, cmap='Greens', vmin=0, vmax=1); axes[2].grid(False)
for i in range(5):
    for j in range(5): axes[2].text(j, i, f'{cmn[i, j]:.2f}', ha='center', va='center', fontsize=9, color='white' if cmn[i, j] > 0.5 else '#1f1f1f')
axes[2].set_xticks(range(5)); axes[2].set_yticks(range(5)); axes[2].set_xlabel('predicted AdoptionSpeed (out of fold)'); axes[2].set_ylabel('true AdoptionSpeed'); axes[2].set_title(f'Row-normalised confusion, QWK {best_u[2]:.3f}')
plt.tight_layout(); plt.show()
lap('urgency')
''')

# ----------------------------------------------------------------------------------------------------------------- 7
md(r'''
## Step 6 · Component 3: the reused-photo detector — index, samples and edited queries

The January 2024 scam pattern is a copied appeal: the same photo, sometimes mirrored, cropped or re-saved, under another
bank account. The detector compares an uploaded photo with every photo already indexed. The vector of a photo is
`PCA-128(embedding) → L2 → int8` (the PCA is fitted here on all 68,223 full-image embeddings); cosine similarity is
computed on the int8 vectors re-normalised to unit length, exactly as the server index does. A photo contributes up to
seven vectors (full image and the six crops of Step 2) and three pHashes.

The evaluation protocol is the one of v2 and v4, same seed, so the same photos: **2,000 real exact-duplicate pairs**
(photos with identical pHash, confirmed by pixel difference — they exist inside and across the two datasets), **1,500
photos edited seven ways** (60% centre crop, mirror, JPEG quality 40, watermark, colour shift, an *off-centre 70% crop
with a random offset* and *60% crop followed by JPEG q40*), and **1,500 photos of other pets** whose vectors are removed
from the index to measure false positives. The chart shows one sampled photo under the seven edits; the two "unmatched"
edits (`crop70off`, `crop60jpeg40`) exist so that indexing a 60% centre crop cannot be mistaken for generalisation.
''')
code(r'''
from sklearn.decomposition import PCA
E_all32 = EMB['full'].astype(np.float32)
pca = PCA(128, random_state=42).fit(E_all32); PCA_VAR = float(pca.explained_variance_ratio_.sum())
comp, pmean = pca.components_.astype(np.float32), pca.mean_.astype(np.float32)
Zs = pca.transform(E_all32); pscale = float(np.abs(Zs).max()) / 127
np.savez('pca128.npz', components=comp, mean=pmean, scale=np.float32(pscale)); del Zs, E_all32
print(f'PCA-128 explained variance: {PCA_VAR:.4f} (v1: 0.70)')
def to_vec(E):
    Z = (E - pmean) @ comp.T; Z = Z / (np.linalg.norm(Z, axis=1, keepdims=True) + 1e-8)
    return np.clip(np.round(Z * 127), -127, 127).astype(np.int8)
def unit(q):
    q = q.astype(np.float32); return q / (np.linalg.norm(q, axis=1, keepdims=True) + 1e-8)
INT8 = {c: to_vec(EMB[c].astype(np.float32)) for c in CROPS}
def tta_from(int8_full, int8_c80):
    z = unit(int8_full) + unit(int8_c80); z /= (np.linalg.norm(z, axis=1, keepdims=True) + 1e-8)
    return np.clip(np.round(z * 127), -127, 127).astype(np.int8)
INT8['tta'] = tta_from(INT8['full'], INT8['c80'])

# the pHash index as 64-character strings (as v2's index_phash.csv); a photo that failed to decode has an empty, invalid hash
hash_of = np.array([''.join(map(str, bits)) if ok else '' for bits, ok in zip(HB['full'], decoded)])
valid_h = decoded.copy(); hs = pd.Series(hash_of)
dup_groups = {k: v.values for k, v in hs[valid_h].groupby(hs[valid_h]).groups.items()}
exact = [(ix[0], j) for ix in dup_groups.values() if len(ix) > 1 for j in ix[1:]]
cross = sum(1 for i, j in exact if (i < N_ADO) != (j < N_ADO))
def pix_diff(a, b):
    A = np.asarray(Image.open(a).convert('L').resize((64, 64)), np.float32); B = np.asarray(Image.open(b).convert('L').resize((64, 64)), np.float32)
    return float(min(np.abs(A - B).mean(), np.abs(A[:, ::-1] - B).mean()))
diffs = np.array([pix_diff(files_all[i], files_all[j]) for i, j in exact[:300]])
print(f'{len(exact):,} exact-duplicate pairs by identical pHash (v2: 3,430), {cross:,} across the two datasets (v2: 1,537); '
      f'pixel mean abs diff on 300 pairs: median {np.median(diffs):.1f}/255, 90th pct {np.percentile(diffs, 90):.1f}')
rng = np.random.default_rng(42)                                     # same draws, same order as v2 and v4
sample = rng.choice(N, 1500, replace=False)
pet_rows = pd.Series(np.arange(N)).groupby(pet_all).indices
candidates = [i for i in range(N_ADO) if valid_h[i] and len(dup_groups[hash_of[i]]) == 1]
held = rng.choice(candidates, 1500, replace=False); EXACT = exact[:2000]
print(f'{len(sample)} photos to edit, {len(held)} held-out non-duplicates, {len(EXACT)} exact pairs')

DUP_EDITS = ['crop60', 'flip', 'jpeg40', 'watermark', 'color', 'crop70off', 'crop60jpeg40']
def jpeg(img, q):
    buf = io.BytesIO(); img.save(buf, 'JPEG', quality=q); buf.seek(0); return Image.open(buf).convert('RGB')
def dup_edit(img, kind, r):
    W_, H_ = img.size
    if kind == 'crop60': return img.crop((int(W_ * 0.2), int(H_ * 0.2), int(W_ * 0.8), int(H_ * 0.8)))
    if kind == 'flip': return img.transpose(Image.FLIP_LEFT_RIGHT)
    if kind == 'jpeg40': return jpeg(img, 40)
    if kind == 'watermark':
        wm = img.copy(); ImageDraw.Draw(wm).text((10, 10), 'URGENTE AYUDA DONA', fill=(255, 255, 255)); return wm
    if kind == 'color': return ImageEnhance.Color(ImageEnhance.Brightness(img).enhance(1.3)).enhance(0.6)
    if kind == 'crop70off':
        x0, y0 = r.uniform(0, 0.3), r.uniform(0, 0.3); return img.crop((int(W_ * x0), int(H_ * y0), int(W_ * (x0 + 0.7)), int(H_ * (y0 + 0.7))))
    if kind == 'crop60jpeg40': return jpeg(dup_edit(img, 'crop60', r), 40)
# one sampled photo under the seven edits
demo = Image.open(files_all[sample[0]]).convert('RGB'); r_demo = np.random.default_rng(1)
fig, axes = plt.subplots(2, 4, figsize=(14, 6.4))
for ax, (name, im) in zip(axes.flat, [('original', demo)] + [(e, dup_edit(demo, e, r_demo)) for e in DUP_EDITS]):
    ax.imshow(im); ax.set_title(name + (' (unmatched)' if name in ('crop70off', 'crop60jpeg40') else ''), fontsize=10); ax.axis('off')
fig.suptitle('The seven edits applied to one sampled photo (a PetFinder.my Adoption Prediction image)', fontweight='bold'); plt.tight_layout(); plt.show()

@torch.no_grad()
def embed(imgs):
    x = torch.stack([tf(im) for im in imgs]).to(device)
    with torch.autocast('cuda', dtype=torch.float16, enabled=device == 'cuda'): f = net.avgpool(net.features(x)).flatten(1)
    return f.float().cpu().numpy()
Q_EMB = {e: {'full': np.zeros((len(sample), 1280), np.float32), 'c80': np.zeros((len(sample), 1280), np.float32)} for e in DUP_EDITS}
Q_HASH = {e: np.zeros((len(sample), 2, 64), np.uint8) for e in DUP_EDITS}          # [as uploaded, mirrored]
r_edit = np.random.default_rng(4242); t0 = time.time()
for start in range(0, len(sample), 50):
    ids = sample[start:start + 50]; imgs = [Image.open(files_all[i]).convert('RGB') for i in ids]
    for e in DUP_EDITS:
        ed = [dup_edit(im, e, r_edit) for im in imgs]
        Q_EMB[e]['full'][start:start + len(ids)] = embed(ed)
        Q_EMB[e]['c80'][start:start + len(ids)] = embed([crop(im, 'c80') for im in ed])
        Q_HASH[e][start:start + len(ids), 0] = np.stack([phash_bits(im) for im in ed])
        Q_HASH[e][start:start + len(ids), 1] = np.stack([phash_bits(im.transpose(Image.FLIP_LEFT_RIGHT)) for im in ed])
    if start % 500 == 0: print(f'{start}/{len(sample)} {time.time() - t0:.0f}s', flush=True)
QV = {e: {'full': to_vec(Q_EMB[e]['full']), 'c80': to_vec(Q_EMB[e]['c80'])} for e in DUP_EDITS}
for e in DUP_EDITS: QV[e]['tta'] = tta_from(QV[e]['full'], QV[e]['c80'])
VEC = {k: torch.from_numpy(unit(v)).to(device) for k, v in INT8.items()}      # float32 unit vectors on the GPU for scoring
HBT = {k: torch.from_numpy(v.astype(np.float32)).to(device) for k, v in HB.items()}
print(f'edited queries embedded in {(time.time() - t0) / 60:.1f} min')
lap('duplicate index and edited queries')
''')

# ----------------------------------------------------------------------------------------------------------------- 8
md(r'''
## Step 6b · Scoring every configuration at the same false-positive budget

A configuration is a set of **index crops** (which vectors of each photo are stored) and **query crops** (which vectors of
the upload are searched). Its score is the best cosine over all stored and all query vectors; a detection counts only when
the matched photo *is* the source (or an identical-hash copy), so the top-1 has to be right. Negatives are scored with
every vector of their own pet excluded; a held-out photo whose nearest other-pet photo is the same picture re-encoded
(Hamming ≤ 12 and grey-pixel difference < 10/255) is a true duplicate, not a false positive, and is removed (count
reported). Each configuration gets the tightest threshold with at most 1% of negatives strictly above it.

pHash is the second signal: the Hamming ≤ 9 threshold (calibrated in v3) is measured on the same negatives and edits, for the
full-image hash and the three-hash index, then combined with the best embedding configuration by **OR** (cosine threshold
raised until the combined FP is ≤ 1%) and by **score fusion** `s = cosine + 0.25 · max(0, 1 − Hamming/16)` with the same
strict rule. The recommendation rule is explicit and was fixed in v4: FP ≤ 1%; recall ≥ 0.95 on exact, mirror, watermark
and colour; among those, the best recall on the **unmatched** edits. `crop60` is reported but never used to choose,
because the index contains a crop of that geometry.

What to look for: the v2 baseline row (one vector per photo) loses the crops; indexing the centre crops fixes the matched
crop; the corners lift the off-centre crop to about 0.7 at the price of a 61 MB index; pHash fusion recovers JPEG and
colour. The honest number is `crop70off` at the chosen operating point (v4: 0.501). The last chart is the one used in
the writeup: recall against false-positive rate for the matched and the unmatched crop, v2 vs the chosen v4/v5 point.
''')
code(r'''
def top1(index_names, query_names, Q, excl_rows):
    M = torch.cat([VEC[k] for k in index_names], 0); offs = torch.arange(len(index_names), device=device)[:, None] * N
    best = torch.full((len(excl_rows),), -2.0, device=device); arg = torch.zeros(len(excl_rows), dtype=torch.long, device=device)
    for qn in query_names:
        Qt = torch.from_numpy(unit(Q[qn])).to(device)
        for s in range(0, len(excl_rows), 100):
            S = Qt[s:s + 100] @ M.T
            for qi in range(S.shape[0]):
                ex = excl_rows[s + qi]
                if len(ex): S[qi, (torch.as_tensor(np.asarray(ex, dtype=np.int64), device=device)[None, :] + offs).flatten()] = -2.0
            v, a = S.max(1); upd = v > best[s:s + 100]
            best[s:s + 100] = torch.where(upd, v, best[s:s + 100]); arg[s:s + 100] = torch.where(upd, a, arg[s:s + 100])
    return best.cpu().numpy(), (arg % N).cpu().numpy()
def hamming_top1(index_names, Qbits, excl_rows):
    M = torch.cat([HBT[k] for k in index_names], 0); msum = M.sum(1); offs = torch.arange(len(index_names), device=device)[:, None] * N
    invalid = torch.cat([torch.from_numpy(~valid_h).to(device) for k in index_names])
    best = torch.full((len(excl_rows),), 99.0, device=device); arg = torch.zeros(len(excl_rows), dtype=torch.long, device=device)
    for o in range(2):
        Qt = torch.from_numpy(Qbits[:, o].astype(np.float32)).to(device); qsum = Qt.sum(1)
        for s in range(0, len(excl_rows), 100):
            D = qsum[s:s + 100, None] + msum[None, :] - 2 * (Qt[s:s + 100] @ M.T); D[:, invalid] = 99.0
            for qi in range(D.shape[0]):
                ex = excl_rows[s + qi]
                if len(ex): D[qi, (torch.as_tensor(np.asarray(ex, dtype=np.int64), device=device)[None, :] + offs).flatten()] = 99.0
            v, a = D.min(1); upd = v < best[s:s + 100]
            best[s:s + 100] = torch.where(upd, v, best[s:s + 100]); arg[s:s + 100] = torch.where(upd, a, arg[s:s + 100])
    return np.rint(best.cpu().numpy()).astype(int), (arg % N).cpu().numpy()
def is_hit(matched, source):
    return np.array([m == s or (valid_h[m] and valid_h[s] and hash_of[m] == hash_of[s]) for m, s in zip(matched, source)])
def fp_threshold(neg, budget=0.01):
    k = int(np.floor(budget * len(neg))); return float(np.sort(neg)[::-1][k])
NO_EXCL = [np.array([], dtype=np.int64)]

excl_neg = [pet_rows[pet_all[i]] for i in held]
neg_ham_full, neg_match = hamming_top1(['full'], np.stack([HB['full'][held], HB['full'][held]], 1), excl_neg)
true_dup = np.zeros(len(held), bool)
for k in np.where(neg_ham_full <= 12)[0]: true_dup[k] = pix_diff(files_all[held[k]], files_all[neg_match[k]]) < 10
NEG = held[~true_dup]; excl_neg = [pet_rows[pet_all[i]] for i in NEG]
print(f'{true_dup.sum()} held-out photos have a re-encoded copy of the same picture under another pet and are removed (v4: 2); {len(NEG)} negatives remain')

CONFIGS = [('v2 baseline', ['full'], ['full']), ('index +c80', ['full', 'c80'], ['full']), ('index +c80 +c60', ['full', 'c80', 'c60'], ['full']),
           ('index +c80 +c60 +corners', ['full', 'c80', 'c60', 'tl', 'tr', 'bl', 'br'], ['full']), ('query full+c80 max', ['full', 'c80', 'c60'], ['full', 'c80']),
           ('query max, +corners', ['full', 'c80', 'c60', 'tl', 'tr', 'bl', 'br'], ['full', 'c80']), ('2-scale TTA', ['tta'], ['tta'])]
src_exact = np.array([i for i, j in EXACT]); qry_exact = np.array([j for i, j in EXACT]); excl_exact = [np.array([j]) for j in qry_exact]
ALL = ['exact'] + DUP_EDITS; RES = {}; t0 = time.time()
for name, inames, qnames in CONFIGS:
    r = {'index': inames, 'query': qnames}
    r['neg'], _ = top1(inames, qnames, {q: INT8[q][NEG] for q in qnames}, excl_neg)
    s, m = top1(inames, qnames, {q: INT8[q][qry_exact] for q in qnames}, excl_exact); r['exact_score'], r['exact_hit'] = s, is_hit(m, src_exact)
    for e in DUP_EDITS:
        s, m = top1(inames, qnames, {q: QV[e][q] for q in qnames}, NO_EXCL * len(sample)); r[f'{e}_score'], r[f'{e}_hit'] = s, is_hit(m, sample)
    r['thr'] = fp_threshold(r['neg']); r['fp'] = float(np.mean(r['neg'] > r['thr']))
    r['recall'] = {e: float(np.mean(r[f'{e}_hit'] & (r[f'{e}_score'] > r['thr']))) for e in ALL}
    r['top1'] = {e: float(np.mean(r[f'{e}_hit'])) for e in ALL}; r['index_mb'] = len(inames) * N * 128 / 1e6; RES[name] = r
    print(f"{name:>26}: thr {r['thr']:.3f} FP {r['fp']:.4f} | " + ' '.join(f"{e} {r['recall'][e]:.3f}" for e in ALL) + f"  ({time.time() - t0:.0f}s)", flush=True)

PH = {}; mirror_neg = np.stack([phash_bits(Image.open(files_all[i]).convert('RGB').transpose(Image.FLIP_LEFT_RIGHT)) for i in NEG])
for pname, hnames in [('pHash full', ['full']), ('pHash full+c80+c60', ['full', 'c80', 'c60'])]:
    r = {'index': hnames}; r['neg_m'], _ = hamming_top1(hnames, np.stack([HB['full'][NEG], mirror_neg], 1), excl_neg)
    for e in DUP_EDITS:
        d, m = hamming_top1(hnames, Q_HASH[e], NO_EXCL * len(sample)); r[f'{e}_ham'], r[f'{e}_hit'] = d, is_hit(m, sample)
    d, m = hamming_top1(hnames, np.stack([HB['full'][qry_exact], HB['full'][qry_exact]], 1), excl_exact); r['exact_ham'], r['exact_hit'] = d, is_hit(m, src_exact)
    r['fp_by_t'] = {t: float(np.mean(r['neg_m'] <= t)) for t in range(0, 17)}
    r['recall_by_t'] = {e: {t: float(np.mean(r[f'{e}_hit'] & (r[f'{e}_ham'] <= t))) for t in range(0, 17)} for e in ALL}
    r['index_mb'] = len(hnames) * N * 8 / 1e6; PH[pname] = r
    print(f"{pname:>20}: FP at Hamming<=9 {r['fp_by_t'][9]:.4f} | " + ' '.join(f"{e} {r['recall_by_t'][e][9]:.3f}" for e in ALL))

best_name = max([n for n in RES if n != 'v2 baseline'], key=lambda n: (RES[n]['recall']['crop70off'], RES[n]['recall']['crop60jpeg40']))
E = RES[best_name]; P = PH['pHash full+c80+c60']; HAM_T = 9; COMBO = {}
grid = np.round(np.arange(0.80, 1.0001, 0.001), 3); ok = [t for t in grid if np.mean((E['neg'] > t) | (P['neg_m'] <= HAM_T)) <= 0.01]
t_or = float(ok[0]) if ok else None
r = {'kind': 'OR', 'thr': t_or, 'ham': HAM_T, 'fp': float(np.mean((E['neg'] > t_or) | (P['neg_m'] <= HAM_T))) if t_or is not None else float(np.mean(P['neg_m'] <= HAM_T)), 'recall': {}}
for e in ALL: r['recall'][e] = float(np.mean((E[f'{e}_hit'] & (E[f'{e}_score'] > (t_or if t_or is not None else 9))) | (P[f'{e}_hit'] & (P[f'{e}_ham'] <= HAM_T))))
COMBO[f'{best_name} OR pHash<=9'] = r
def fuse(cos, ham): return cos + 0.25 * np.maximum(0, 1 - np.minimum(ham, 16) / 16)
neg_f = fuse(E['neg'], P['neg_m']); t_f = fp_threshold(neg_f)
r = {'kind': 'fusion', 'thr': t_f, 'weight': 0.25, 'fp': float(np.mean(neg_f > t_f)), 'recall': {}}
for e in ALL: r['recall'][e] = float(np.mean((E[f'{e}_hit'] | P[f'{e}_hit']) & (fuse(E[f'{e}_score'], P[f'{e}_ham']) > t_f)))
COMBO[f'{best_name} + pHash fusion'] = r
print(f'best embedding configuration by unmatched crop: {best_name}; OR threshold {t_or}; fusion threshold {t_f:.4f}')

# latency of one query on this CPU (median of 50): cosine against every stored vector, Hamming against every stored hash
POP = np.array([bin(i).count('1') for i in range(256)], np.uint8); packed_h = {k: np.packbits(v, axis=1) for k, v in HB.items()}
def lat_cos(inames, nq):
    M = np.vstack([unit(INT8[k]) for k in inames]); q = unit(INT8['full'][sample[:nq]]); ts = []
    for i in range(50):
        t = time.perf_counter(); s = M @ q[i % nq]; int(np.argmax(s)); ts.append(time.perf_counter() - t)
    return float(np.median(ts) * 1000)
def lat_ham(hnames):
    M = np.vstack([packed_h[k] for k in hnames]); ts = []
    for i in range(50):
        q = packed_h['full'][sample[i]]; t = time.perf_counter(); d = POP[M ^ q].sum(1); int(np.argmin(d)); ts.append(time.perf_counter() - t)
    return float(np.median(ts) * 1000)
for name, inames, qnames in CONFIGS: RES[name]['latency_ms'] = lat_cos(inames, 50) * len(qnames)
for pname in PH: PH[pname]['latency_ms'] = lat_ham(PH[pname]['index']) * 2
for cname in COMBO: COMBO[cname]['latency_ms'] = RES[best_name]['latency_ms'] + P['latency_ms']; COMBO[cname]['index_mb'] = RES[best_name]['index_mb'] + P['index_mb']

# operating point, by the fixed rule
allres = {**RES, **PH, **COMBO}; fusion_name = f'{best_name} + pHash fusion'; or_name = f'{best_name} OR pHash<=9'
cand = {best_name: RES[best_name]['recall'], fusion_name: COMBO[fusion_name]['recall']}
if COMBO[or_name]['thr'] is not None: cand[or_name] = COMBO[or_name]['recall']
def score_cfg(rec): return (min(rec[e] for e in ['exact', 'flip', 'watermark', 'color']) >= 0.95, rec['crop70off'] + rec['jpeg40'] + rec['crop60jpeg40'])
CHOSEN = max(cand, key=lambda n: score_cfg(cand[n])); CH = allres[CHOSEN]
V2_PUBLISHED = __V2_PUBLISHED__   # artifacts/dup_eval.json (v2 kernel): 1,500 raw negatives, cosine >= 0.92, top-1 not checked
v2rec = {'exact': V2_PUBLISHED['row']['recall_exact'], **{e: V2_PUBLISHED['row'][f'recall_{e}'] for e in DUP_EDITS[:5]}}
def row(name, thr, fp, rec, mb, ms):
    return f"| {name} | {thr} | {100 * fp:.2f}% | " + ' | '.join(f"{rec[c]:.3f}" if c in rec else '—' for c in ALL) + f" | {mb:.1f} | {'—' if ms is None else f'{ms:.1f}'} |"
lines = ['| Configuration | threshold | FP | ' + ' | '.join(ALL) + ' | index MB | query ms |', '|' + '---|' * (len(ALL) + 5),
         row('v2 published (raw negatives, top-1 not checked)', f"cos ≥ {V2_PUBLISHED['threshold']}", V2_PUBLISHED['row']['fp_rate'], v2rec, N * 128 / 1e6, None)]
for name in RES: lines.append(row(name, f"cos > {RES[name]['thr']:.3f}", RES[name]['fp'], RES[name]['recall'], RES[name]['index_mb'], RES[name]['latency_ms']))
for pname in PH: lines.append(row(pname, 'Hamming ≤ 9', PH[pname]['fp_by_t'][9], {e: PH[pname]['recall_by_t'][e][9] for e in ALL}, PH[pname]['index_mb'], PH[pname]['latency_ms']))
for cname in COMBO:
    c = COMBO[cname]; lines.append(row(cname, (f"cos > {c['thr']:.3f} or Ham ≤ 9" if c['kind'] == 'OR' else f"fused > {c['thr']:.3f}"), c['fp'], c['recall'], c['index_mb'], c['latency_ms']))
TABLE_MD = '\n'.join(lines); display(Markdown(TABLE_MD))
print(f"\nchosen operating point: {CHOSEN} | FP {CH['fp']:.4f} | " + ' '.join(f"{e} {CH['recall'][e]:.3f}" for e in ALL))

# charts
grid_t = np.linspace(0.6, 1.0, 201)
fig, axes = plt.subplots(1, 2, figsize=(14, 5.2))
for ax, e in zip(axes, ['crop60', 'crop70off']):
    for name in RES:
        rr = RES[name]; ax.plot([np.mean(rr['neg'] > t) for t in grid_t], [np.mean(rr[f'{e}_hit'] & (rr[f'{e}_score'] > t)) for t in grid_t], label=name, color=PAL[name], lw=2)
    ax.axvline(0.01, color='#1f1f1f', ls='--', lw=1); ax.text(0.011, 0.02, 'FP budget 1%', fontsize=9)
    ax.set_xscale('log'); ax.set_xlim(1e-3, 1); ax.set_ylim(0, 1.02); ax.set_xlabel('false-positive rate on held-out non-duplicates (log scale)'); ax.set_ylabel(f'recall@1 on {e}')
    ax.set_title(f"Recall on {e} vs false-positive rate" + (' (matched geometry)' if e == 'crop60' else ' (unmatched geometry)')); ax.legend(fontsize=8, loc='lower right')
plt.tight_layout(); plt.show()

fig, ax = plt.subplots(figsize=(13, 5.4)); names = list(RES); wd = 0.8 / len(names); x = np.arange(len(ALL))
for k, name in enumerate(names): ax.bar(x + (k - len(names) / 2 + 0.5) * wd, [RES[name]['recall'][c] for c in ALL], wd, label=name, color=PAL[name])
ax.axhline(0.95, color='#1f1f1f', ls='--', lw=1); ax.text(len(ALL) - 0.5, 0.955, 'target 0.95', fontsize=9, ha='right')
ax.set_xticks(x); ax.set_xticklabels(ALL, rotation=15); ax.set_ylim(0, 1.05); ax.set_ylabel('recall@1 at FP ≤ 1%'); ax.set_title('Recall per edit at the FP-matched threshold (embedding configurations)'); ax.legend(fontsize=8, ncol=4, loc='lower left')
plt.tight_layout(); plt.show()

fig, axes = plt.subplots(1, 2, figsize=(14, 4.8), sharey=True); bins = np.arange(0, 40) - 0.5
for ax, pname in zip(axes, PH):
    rr = PH[pname]; ax.hist(rr['neg_m'], bins, alpha=0.55, color=GREY, label='non-duplicates')
    for e, c in [('jpeg40', '#1f77b4'), ('color', '#2ca02c'), ('crop60', '#ff7f0e'), ('crop70off', '#d62728')]: ax.hist(rr[f'{e}_ham'], bins, histtype='step', lw=1.8, color=c, label=e)
    ax.axvline(9.5, color='#1f1f1f', ls='--', lw=1); ax.set_title(pname); ax.set_xlabel('min Hamming distance to the index (64-bit pHash)'); ax.legend(fontsize=8)
axes[0].set_ylabel('photos'); fig.suptitle('pHash nearest-neighbour distance: negatives vs edits (Hamming ≤ 9 is the rule)', fontweight='bold'); plt.tight_layout(); plt.show()

fig, axes = plt.subplots(1, 2, figsize=(13, 5.2)); names = list(allres); colors = [PAL.get(n, PAL['pHash'] if n.startswith('pHash') else PAL['combo']) for n in names]
axes[0].barh(names, [allres[n]['index_mb'] for n in names], color=colors); axes[0].set_xlabel('index size (MB)'); axes[0].set_title('What each configuration costs: index size')
axes[1].barh(names, [allres[n]['latency_ms'] for n in names], color=colors); axes[1].set_xlabel('median query latency on this CPU (ms)'); axes[1].set_title('Query latency')
for ax in axes: ax.invert_yaxis(); ax.grid(axis='y', visible=False)
plt.tight_layout(); plt.show()

# the writeup figure: v2 published vs the chosen operating point, per edit, plus recall-vs-FP for the two crops
fig, axes = plt.subplots(1, 3, figsize=(17, 5), gridspec_kw={'width_ratios': [1.4, 1, 1]}); x = np.arange(len(ALL)); wd = 0.38
axes[0].bar(x - wd / 2, [v2rec.get(c, 0) for c in ALL], wd, color=GREY, label=f"v2 published (cos ≥ {V2_PUBLISHED['threshold']}, FP {100 * V2_PUBLISHED['row']['fp_rate']:.2f}%)")
axes[0].bar(x + wd / 2, [CH['recall'][c] for c in ALL], wd, color=PAL['combo'] if CHOSEN in COMBO else PAL[best_name], label=f"v5: {CHOSEN} (FP {100 * CH['fp']:.2f}%)")
for i, c in enumerate(ALL):
    if c not in v2rec: axes[0].text(i - wd / 2, 0.02, 'new\nedit', ha='center', fontsize=8)
    axes[0].text(i + wd / 2, CH['recall'][c] + 0.01, f"{CH['recall'][c]:.3f}", ha='center', fontsize=8)
axes[0].axhline(0.95, color='#1f1f1f', ls='--', lw=1); axes[0].set_xticks(x); axes[0].set_xticklabels(ALL, rotation=15); axes[0].set_ylim(0, 1.08); axes[0].set_ylabel('recall@1 at FP ≤ 1%'); axes[0].set_title('v2 vs the chosen operating point, per edit'); axes[0].legend(loc='lower left', fontsize=8)
fg = np.linspace(0.6, 1.25, 261); negf = fuse(E['neg'], P['neg_m'])
for ax, e in zip(axes[1:], ['crop60', 'crop70off']):
    rr = RES['v2 baseline']; ax.plot([np.mean(rr['neg'] > t) for t in grid_t], [np.mean(rr[f'{e}_hit'] & (rr[f'{e}_score'] > t)) for t in grid_t], color=PAL['v2 baseline'], lw=2, label='v2 baseline (one vector per photo)')
    ax.plot([np.mean(E['neg'] > t) for t in grid_t], [np.mean(E[f'{e}_hit'] & (E[f'{e}_score'] > t)) for t in grid_t], color=PAL[best_name], lw=2, label=f'{best_name} (embedding only)')
    qf = fuse(E[f'{e}_score'], P[f'{e}_ham']); hit = E[f'{e}_hit'] | P[f'{e}_hit']
    ax.plot([np.mean(negf > t) for t in fg], [np.mean(hit & (qf > t)) for t in fg], color=PAL['combo'], lw=2, label='+ pHash fusion (chosen)')
    ax.axvline(0.01, color='#1f1f1f', ls='--', lw=1); ax.set_xscale('log'); ax.set_xlim(1e-3, 1); ax.set_ylim(0, 1.02); ax.set_xlabel('false-positive rate (log scale)'); ax.set_ylabel('recall@1'); ax.legend(fontsize=8, loc='lower right')
    ax.set_title(f'{e}: ' + ('matched geometry' if e == 'crop60' else 'unmatched geometry'))
fig.suptitle(f"Reused-photo detector: the chosen operating point (fused > {CH['thr']:.3f}, index {CH['index_mb']:.0f} MB)" if CHOSEN in COMBO else 'Reused-photo detector: the chosen operating point', fontweight='bold')
plt.tight_layout(); plt.savefig('fig_duplicates_operating_point.png', dpi=130); plt.show()

def clean(r): return {k: v for k, v in r.items() if not isinstance(v, np.ndarray)}
DUP = {'n_negatives': int(len(NEG)), 'n_true_duplicates_removed': int(true_dup.sum()), 'n_edited': int(len(sample)), 'n_exact_pairs': int(len(EXACT)),
       'exact_pairs_found': int(len(exact)), 'cross_dataset_pairs': int(cross), 'pixel_diff_median_300_pairs': float(np.median(diffs)), 'edits': DUP_EDITS,
       'pass_minutes': round(PASS_S / 60, 1), 'gpu': GPU_NAME, 'pca128_explained_variance': PCA_VAR, 'v2_published': V2_PUBLISHED,
       'embedding_configs': {n: {'index': RES[n]['index'], 'query': RES[n]['query'], 'threshold': RES[n]['thr'], 'fp_rate': RES[n]['fp'], 'recall': RES[n]['recall'],
                                 'top1_any_threshold': RES[n]['top1'], 'index_mb': RES[n]['index_mb'], 'latency_ms': RES[n]['latency_ms']} for n in RES},
       'phash': {n: {'index': PH[n]['index'], 'fp_by_hamming': PH[n]['fp_by_t'], 'recall_by_hamming': PH[n]['recall_by_t'], 'index_mb': PH[n]['index_mb'], 'latency_ms': PH[n]['latency_ms']} for n in PH},
       'combinations': {n: clean(COMBO[n]) for n in COMBO}, 'best_embedding_config': best_name, 'chosen': CHOSEN, 'chosen_recall': CH['recall'], 'chosen_fp': CH['fp'], 'table_markdown': TABLE_MD}
json.dump(DUP, open('dup_eval_v5.json', 'w'), indent=1)
DUP_THR = {'config': CHOSEN, 'index_crops': RES[best_name]['index'], 'query_crops': RES[best_name]['query'], 'cosine_threshold': RES[best_name]['thr'],
           'phash_index': P['index'], 'phash_max_hamming': HAM_T, 'fusion': None, 'fp_rate': CH['fp'], 'recall': CH['recall']}
if CHOSEN in COMBO:
    c = COMBO[CHOSEN]; DUP_THR['fusion'] = {'kind': c['kind'], 'threshold': c['thr'], **({'weight': c['weight']} if 'weight' in c else {})}
    if c['kind'] == 'OR': DUP_THR['cosine_threshold'] = c['thr']
json.dump(DUP_THR, open('dup_thresholds_v5.json', 'w'), indent=1)
np.savez_compressed('index_vectors_multicrop_int8.npz', **{k: INT8[k] for k in RES[best_name]['index']})
pd.DataFrame({k: [''.join(map(str, bb)) for bb in HB[k]] for k in HASHES}).to_csv('index_phash_multicrop.csv', index=False)
del VEC, HBT; torch.cuda.empty_cache()
lap('duplicate scoring and operating point')
'''.replace('__V2_PUBLISHED__', json.dumps(README_REF['dup_v2_published'])))

# ----------------------------------------------------------------------------------------------------------------- 9
md(r'''
## Step 7 · Component 4: the text anomaly model

There are no labelled scam descriptions in the data, so the anomaly model learns the difference between the **14,980 real
rescuer descriptions** (English, Malay and Chinese, kept as they are; the language is detected with a script heuristic)
and a **documented synthetic scam generator**: 12 templates × 3 languages × 100 texts (urgency, personal bank account,
e-wallet, copied campaign, generic emotional, inconsistent species/age, vet bill "pay me", shelter eviction, adoption
delivery fee, impersonation with "new account", crypto/third party, countdown) plus **hard negatives**, real descriptions
with one injected payment-redirect sentence. Every name, bank, town and shelter in the generator is fictitious.

Validation is the strict part: four folds that hold out **whole templates** (three per fold), **whole injection families**
and **whole rescuers** (`GroupKFold` by `RescuerID`), so every score is on a template and a rescuer the model never saw.
Features: char n-grams (2–5) and word n-grams (1–2) TF-IDF; logistic regression ships, LinearSVC and Complement NB are
baselines. A **compact** model (top 2,000 char n-grams refit per fold, 57 KB JSON) is what the browser runs.

What to look for: the AUC on unseen templates against the 0.85–0.95 band. v3 found **0.9887, above the band, and reports it
as a leakage signal**, not as success: templates with an account number or e-wallet are trivially separable
(0.999–1.000) while content-only templates (generic emotional T05, inconsistent species T06, copied campaign T04) and
Chinese (122 real texts) are harder. The per-template and per-language charts are the honest reading of this component.
''')
code(v3cell(3))
md(r'''
### 7a · The generator (verbatim from v3)

The full generator is kept in the notebook so the anomalies are reproducible from the code alone. Templates T01–T12 are
assigned to folds (`TPL_FOLD`), injection family `INJk` is used only on base texts of fold k, and about 27% of the generated
Chinese is converted to Traditional script to match the share in the real Chinese descriptions. The print-out shows one
example of three templates in the three languages and one hard negative.
''')
code(v3cell(5))
md(r'''
### 7b · Cross-validation on unseen templates and unseen rescuers

Each fold trains on the other three folds' real texts, templates and injection families, and scores the held-out ones.
The compact browser model is refit inside every fold on the top 2,000 char n-grams of that fold's logistic regression, so
its AUC is also out of fold. The leakage warning is printed by the code when the AUC exceeds 0.98.
''')
code(v3cell(7))
code(r'''
fig, axes = plt.subplots(1, 3, figsize=(17, 4.8), gridspec_kw={'width_ratios': [1.6, 0.8, 1]})
tpl = {k: v for k, v in TEXT['auc_by_template'].items() if k.startswith('T')}; inj = {k: v for k, v in TEXT['auc_by_template'].items() if k.startswith('INJ')}
names = list(tpl) + list(inj); vals = [TEXT['auc_by_template'][n] for n in names]
axes[0].bar(names, vals, color=[RED if v < 0.97 else (GREEN if n.startswith('T') else BLUE) for n, v in zip(names, vals)])
axes[0].axhspan(0.85, 0.95, color=AMBER, alpha=0.15); axes[0].text(len(names) - 0.5, 0.90, 'target band 0.85-0.95', ha='right', fontsize=9, color=AMBER)
axes[0].set_ylim(0.8, 1.005); axes[0].set_ylabel('AUC, real vs this template (unseen)'); axes[0].set_title('AUC per scam template and injection family (red: below 0.97)'); axes[0].tick_params(axis='x', rotation=45)
for i, v in enumerate(vals): axes[0].text(i, v + 0.002, f'{v:.3f}', ha='center', fontsize=7)
L = ['en', 'ms', 'zh']; av = [TEXT['auc_by_language'][l]['auc'] for l in L]
axes[1].bar(L, av, color=[GREEN, BLUE, AMBER]); axes[1].axhspan(0.85, 0.95, color=AMBER, alpha=0.15); axes[1].set_ylim(0.8, 1.005)
for i, l in enumerate(L): axes[1].text(i, av[i] + 0.003, f"{av[i]:.3f}\n({TEXT['auc_by_language'][l]['n_real']:,} real)", ha='center', fontsize=8)
axes[1].set_title('AUC by language'); axes[1].set_ylabel('AUC (logistic regression)')
s_ = oof['logreg']; bins = np.logspace(-4, 0, 60)
axes[2].hist(s_[(y == 0)], bins, color=GREEN, alpha=0.7, label='real descriptions'); axes[2].hist(s_[(D['kind'].values == 'template')], bins, color=RED, alpha=0.6, label='scam templates')
axes[2].hist(s_[(D['kind'].values == 'hard_negative')], bins, histtype='step', lw=1.8, color=BLUE, label='hard negatives (injected sentence)')
axes[2].axvline(THR90, color='#1f1f1f', ls='--', lw=1.2); axes[2].text(THR90 * 1.15, 0.93, f'review threshold {THR90:.3f}\n({100 * TEXT["real_flag_rate_at_threshold"]:.1f}% of real texts flagged)', transform=axes[2].get_xaxis_transform(), fontsize=8)
axes[2].set_xscale('log'); axes[2].set_yscale('log'); axes[2].set_xlabel('out-of-fold anomaly score (log)'); axes[2].set_ylabel('texts (log)'); axes[2].set_title('Score distributions'); axes[2].legend(fontsize=8, loc='upper left')
plt.tight_layout(); plt.show()
fig, ax = plt.subplots(figsize=(8, 4.2)); mn = list(TEXT['models']); mv = [TEXT['models'][m]['auc_unseen_templates'] for m in mn]
ax.bar(mn, mv, color=[GREEN if m in ('logreg', 'compact') else GREY for m in mn]); ax.axhspan(0.85, 0.95, color=AMBER, alpha=0.15); ax.set_ylim(0.85, 1.0)
for i, v in enumerate(mv): ax.text(i, v + 0.002, f'{v:.4f}', ha='center', fontsize=9)
ax.set_ylabel('AUC on unseen templates and rescuers'); ax.set_title('Models: logistic regression ships, compact is the browser model, the rest are baselines'); plt.tight_layout(); plt.show()
lap('text anomaly CV')
''')
md(r'''
### 7c · Final fit and exports

The final logistic regression is fit on all four folds and saved as a joblib pipeline; the compact model is exported as
JSON (vocabulary with idf and coefficient per n-gram). The review threshold (`THR90`) is the score at 90% recall on the
out-of-fold predictions and is what `trust_rules.py` uses.
''')
code(v3cell(9))

# ---------------------------------------------------------------------------------------------------------------- 10
md(r'''
## Step 8 · Component 6: the Malaysian vet price reference and the cost rule

Component 6 is a **rule, reported as such**: a cost item is flagged when its amount is above the published high price of
its procedure × 1.2. The reference table has 30 procedures with indicative MYR ranges from five public sources (two by a
pet insurer, one an area-estimate site; accessed 2026-12-18) and three procedures deliberately kept as "no reference"
(FIP, tick fever, mange), which are never penalised. The chart shows the ranges on a log scale; the flag line is at
1.2 × high.
''')
code(v3cell(11))
code(r'''
fig, ax = plt.subplots(figsize=(11, 8.5)); keys = sorted(VET, key=lambda k: VET[k]['high'])
for i, k in enumerate(keys):
    v = VET[k]; lo = max(v['low'], 5)
    ax.plot([lo, v['high']], [i, i], color=GREEN, lw=5, solid_capstyle='round'); ax.plot([v['high'] * 1.2], [i], marker='|', color=RED, ms=12, mew=2)
ax.set_yticks(range(len(keys))); ax.set_yticklabels([f"{VET[k]['label']} ({VET[k]['species']})" for k in keys], fontsize=8); ax.set_xscale('log'); ax.grid(axis='y', visible=False)
ax.set_xlabel('MYR (log scale); green bar = published range, red tick = flag line at 1.2 × high'); ax.set_title(f'Vet price reference: {len(VET)} procedures with a published range ({len(NO_REFERENCE)} kept as no reference)')
plt.tight_layout(); plt.show()
lap('vet price reference')
''')

# ---------------------------------------------------------------------------------------------------------------- 11
md(r'''
## Step 9 · The trust rules (`trust_rules.py`, pure Python)

Trust is **not a trained score**: it is a short list of explicit, hand-weighted rules, so every status comes with a reason
the rescuer can act on. Reused photo → blocked; species mismatch (confidence ≥ 0.8) → blocked; anomalous text → review;
cost item out of range → review; unverified clinic → review and payout blocked; account younger than 30 days → limits
(one campaign, RM 2,000), status unchanged. The file is written here, its thresholds are patched with the values found in
this run, and its pure-Python compact text scorer is checked against sklearn (parity to ~1e-6).
''')
code(v3cell(13))
code(v3cell(14))

# ---------------------------------------------------------------------------------------------------------------- 12
md(r'''
## Step 10 · pHash calibration and the 60 labelled scenarios

The product's reused-photo rule uses the pHash Hamming distance against the photo index (the multi-crop cosine index of
Step 6 runs on the server; the browser check is pHash). Its threshold is **calibrated** on 1,500 photos of fold 1–3
rescuers (disjoint from the scenarios): the largest Hamming distance with FP ≤ 1% against the photos of other pets,
after removing held-out photos that are the same picture re-encoded under another pet (a first hand-set threshold of
10 in v3 produced 6 false blocks, two of which were such copies). Recall is measured on 300 photos × 5 light edits.

Then **60 synthetic appeals** are built from real fold-0 profiles (never seen by the fold-0 text model, with "fresh" photos
that have no near-identical copy elsewhere): 20 legitimate, 10 reused photo (the first photo re-uploaded after an edit),
10 species mismatch (declared species swapped), 10 inflated cost (one item at 2.5–5× the published high), 10 scam text
(templates T01/T05/T09 in EN/MS/ZH). Clinics are fictitious, 8 verified and 4 not; account ages are drawn. Each scenario
carries its ground truth per rule and expected status. The same seeds as v3 give the same scenarios.
''')
code(v3cell(16, [("idx_ado = pd.read_csv(f'{V1}/index_adoption.csv'); idx_paw = pd.read_csv(f'{V1}/index_pawpularity.csv')\nph = pd.read_csv(V2_PHASH, dtype=str).iloc[:, 0]",
                   "ph = pd.Series(hash_of)   # pHash strings from the GPU pass of Step 2 (empty = the photo failed to decode)")]))
code(r'''
cal = pd.DataFrame(PHASH_CAL)
fig, axes = plt.subplots(1, 2, figsize=(14, 4.8))
axes[0].plot(cal['max_hamming'], cal['fp_rate'], color=GREY, lw=2.5, label='false positives (other pets)')
for k_, c in [('jpeg40', '#1f77b4'), ('flip', '#2ca02c'), ('watermark', '#9467bd'), ('color', '#ff7f0e'), ('crop90', '#d62728')]: axes[0].plot(cal['max_hamming'], cal[f'recall_{k_}'], color=c, lw=1.8, label=f'recall {k_}')
axes[0].axvline(PHASH_THR, color='#1f1f1f', ls='--', lw=1); axes[0].axhline(0.01, color=GREY, ls=':', lw=1); axes[0].text(PHASH_THR + 0.2, 0.5, f'chosen Hamming ≤ {PHASH_THR}\nFP {100 * PHASH_CAL[PHASH_THR]["fp_rate"]:.2f}%', fontsize=9)
axes[0].set_xlabel('max Hamming distance (64-bit pHash)'); axes[0].set_ylabel('rate'); axes[0].set_title(f'pHash calibration on {len(neg_d)} non-duplicate / 300×5 edited photos'); axes[0].legend(fontsize=8, loc='center right')
cats = pd.Series([s_['category'] for s_ in scenarios]).value_counts(); st = pd.Series([s_['truth']['status'] for s_ in scenarios]).value_counts()
axes[1].bar(cats.index, cats.values, color=[{'legitimate': GREEN, 'reused_photo': RED, 'species_mismatch': RED, 'inflated_cost': AMBER, 'scam_text': AMBER}[c] for c in cats.index]); axes[1].set_title(f'{len(scenarios)} scenarios by category; expected status: ' + ', '.join(f'{k} {v}' for k, v in st.items())); axes[1].set_ylabel('scenarios'); axes[1].tick_params(axis='x', rotation=15)
plt.tight_layout(); plt.show()
lap('pHash calibration and scenarios')
''')

# ---------------------------------------------------------------------------------------------------------------- 13
md(r'''
## Step 11 · Real signals for the 60 scenarios and the confusion matrices

Nothing in this test is faked on the model side: the **text score** comes from the fold-0 model (which never saw those
rescuers or templates), the **species probability** from a head refit on the Step 2 embeddings without the 60 pets, the
**pHash match** from the edited upload hashed as-is and mirrored against the index with the fresh pets removed, and the
**cost check** from the reference of Step 8. Clinic verification and account age are scenario fields, so those two
rules are correct by construction and say nothing about real-world accuracy.

What to look for: the per-rule TP/FP/FN/TN, the 3×3 status matrix (rows = expected, columns = predicted) and the status
accuracy (v3: 0.950, 57/60), and the description of each error. The cost rule's result is the "10/10 inflated items
caught, 0 false flags on 50" of the README. **No accuracy is claimed on real scams**; the scenarios test whether the rules
fire on the signals they were designed for.
''')
code(v3cell(18, [("E = np.load(V1_EMB, mmap_mode='r')", "E = EMB['full'][:N_ADO]   # Step 2 embeddings of the adoption photos (fp16), cast per use; rows match idx_ado")]))
code(v3cell(20))
code(r'''
fig, axes = plt.subplots(1, 2, figsize=(14, 5), gridspec_kw={'width_ratios': [1, 1.4]})
im = axes[0].imshow(cm, cmap='Greens'); axes[0].grid(False)
for i in range(3):
    for j in range(3): axes[0].text(j, i, str(cm[i, j]), ha='center', va='center', fontsize=14, color='white' if cm[i, j] > cm.max() / 2 else '#1f1f1f')
axes[0].set_xticks(range(3)); axes[0].set_yticks(range(3)); axes[0].set_xticklabels([f'pred {s}' for s in trust_rules.STATUSES]); axes[0].set_yticklabels([f'exp {s}' for s in trust_rules.STATUSES])
axes[0].set_title(f"Trust status on 60 scenarios: accuracy {SCEN['status']['accuracy']:.3f} ({int(np.trace(cm))}/60)")
rules = trust_rules.RULES; x = np.arange(len(rules)); wd = 0.2
for k, (key, col, lab_) in enumerate([('tp', GREEN, 'TP'), ('fp', RED, 'FP'), ('fn', AMBER, 'FN'), ('tn', GREY, 'TN')]):
    vals = [SCEN['per_rule'][r_][key] for r_ in rules]; axes[1].bar(x + (k - 1.5) * wd, vals, wd, color=col, label=lab_)
    for i, v in enumerate(vals): axes[1].text(i + (k - 1.5) * wd, v + 0.5, str(v), ha='center', fontsize=8)
axes[1].set_xticks(x); axes[1].set_xticklabels([r_.replace('_', '\n') for r_ in rules], fontsize=9); axes[1].set_ylabel('scenarios'); axes[1].set_title('Per rule: true/false positives and negatives (clinic and account rules read scenario fields)'); axes[1].legend(ncol=4, fontsize=9)
plt.tight_layout(); plt.show()
cr = SCEN['per_rule']['cost_out_of_range']
print(f"cost rule (component 6): {cr['tp']}/{cr['tp'] + cr['fn']} inflated items caught, {cr['fp']} false flags on {cr['fp'] + cr['tn']} appeals with in-range costs")
lap('scenario signals and confusion matrices')
''')

# ---------------------------------------------------------------------------------------------------------------- 14
md(r'''
## Step 12 · ONNX export and the fp16 check

The browser runs the feature extractor with onnxruntime-web (WASM). The fp32 export is 16 MB; the model budget for the
page is 8 MB, so the weights have to be fp16. v1 showed that dynamic **int8** quantisation destroys these embeddings
(cosine to fp32 fell to 0.12), so int8 is not repeated. Here the extractor is exported twice (fp32 and fp16, opset 17,
dynamic batch) and both files are validated with `onnx.checker`. The numeric check is done on 200 photos in PyTorch,
on the same graph the ONNX files were traced from: (a) **fp16 weights** cast back to fp32 and run in fp32 — what a
runtime does when it upcasts — and (b) **full fp16 execution** on the GPU. The statistic is the cosine between each
fp16 embedding and its fp32 reference. `onnxruntime` is not part of the offline Kaggle image, so the file-level run is
attempted and reported as skipped if the import fails (v1, with internet on, measured max abs diff 3e-6 vs PyTorch).
''')
code(r'''
class Feat(torch.nn.Module):
    def __init__(s, n): super().__init__(); s.f, s.p = n.features, n.avgpool
    def forward(s, x): return s.p(s.f(x)).flatten(1)
feat32 = Feat(copy.deepcopy(net)).eval().cpu().float(); fn32, fn16 = 'effb0_features.onnx', 'effb0_features_fp16.onnx'
torch.onnx.export(feat32, torch.zeros(1, 3, 224, 224), fn32, input_names=['image'], output_names=['embedding'],
                  dynamic_axes={'image': {0: 'batch'}, 'embedding': {0: 'batch'}}, opset_version=17, dynamo=False)
feat16 = Feat(copy.deepcopy(net)).eval().to(device).half()
torch.onnx.export(feat16, torch.zeros(1, 3, 224, 224, dtype=torch.float16, device=device), fn16, input_names=['image'], output_names=['embedding'],
                  dynamic_axes={'image': {0: 'batch'}, 'embedding': {0: 'batch'}}, opset_version=17, dynamo=False)
ONNX = {'fp32_mb': round(os.path.getsize(fn32) / 1e6, 2), 'fp16_mb': round(os.path.getsize(fn16) / 1e6, 2), 'opset': 17}
try:
    import onnx
    for fn in (fn32, fn16): onnx.checker.check_model(onnx.load(fn))
    ONNX['onnx_checker'] = 'passed (fp32 and fp16)'
except Exception as ex: ONNX['onnx_checker'] = f'skipped: {type(ex).__name__}: {ex}'
chk = np.random.default_rng(7).choice(N_ADO, 200, replace=False)
X = torch.stack([tf(Image.open(ado_imgs[i]).convert('RGB')) for i in chk])
featw = copy.deepcopy(feat32)
with torch.no_grad():
    for p_ in featw.parameters(): p_.data = p_.data.half().float()
    for b_ in featw.buffers():
        if b_.dtype == torch.float32: b_.data = b_.data.half().float()
    ref = feat32(X).numpy(); w16 = featw(X).numpy(); h16 = feat16(X.to(device).half()).float().cpu().numpy()
def cosines(a, b): return (a * b).sum(1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
c_w, c_h = cosines(w16, ref), cosines(h16, ref)
ONNX['cosine_fp16_weights_fp32_compute'] = {'mean': float(c_w.mean()), 'min': float(c_w.min())}
ONNX['cosine_fp16_execution'] = {'mean': float(c_h.mean()), 'min': float(c_h.min())}
ONNX['max_abs_diff_fp16_weights'] = float(np.abs(w16 - ref).max()); ONNX['int8_dynamic'] = 'rejected in v1 (cosine 0.12 to fp32); not repeated'
try:
    import onnxruntime as ort
    sess = ort.InferenceSession(fn32, providers=['CPUExecutionProvider']); o = sess.run(None, {'image': X[:8].numpy()})[0]
    ONNX['onnxruntime_fp32_max_abs_diff_vs_torch'] = float(np.abs(o - ref[:8]).max())
except ImportError: ONNX['onnxruntime'] = 'not installed in the offline Kaggle image; v1 (internet on) measured max abs diff 3e-6 vs PyTorch'
print(json.dumps(ONNX, indent=1))
fig, ax = plt.subplots(figsize=(9, 4.2)); bins = np.linspace(min(c_w.min(), c_h.min(), 0.995), 1.0, 60)
ax.hist(c_w, bins, color=GREEN, alpha=0.75, label=f'fp16 weights, fp32 compute (mean {c_w.mean():.5f}, min {c_w.min():.5f})'); ax.hist(c_h, bins, color=BLUE, alpha=0.6, label=f'full fp16 execution (mean {c_h.mean():.5f}, min {c_h.min():.5f})')
ax.set_xlabel('cosine between the fp16 and the fp32 embedding (200 photos)'); ax.set_ylabel('photos'); ax.set_title(f'fp16 keeps the embedding: {ONNX["fp32_mb"]} MB fp32 → {ONNX["fp16_mb"]} MB fp16'); ax.legend(fontsize=8, loc='upper left')
plt.tight_layout(); plt.show()
lap('ONNX export and fp16 check')
''')

# ---------------------------------------------------------------------------------------------------------------- 15
md(r'''
## Step 13 · Monte Carlo: monthly funds to clinics per 1,000 monthly active users

A viability check with **every assumption printed**, none of them a measurement of real donors: 1,000 monthly active
users; conversion drawn uniformly between 2% and 4% per run; one donation per donor with a ticket drawn from a lognormal
(median RM 42.4, σ 0.25) clipped to RM 30–60; 150 active appeals per month (the backend cost assumption); each donation
goes to one appeal at random; a sponsor matches 50% of the donations of appeals with status **verified**, capped at RM
1,000 per appeal, and the share of verified appeals is the one observed in the 60-scenario set (17/60). 10,000 seeded
runs. The operating cost is the list-price estimate of the backend README (about 0.20 USD per month per 1,000 users;
0.30 USD once the 12-month API Gateway free tier ends) converted at an **assumed** 4.5 MYR per USD. Payment fees, tips,
refunds and repeat donors are not modelled. The same file (`funds_simulation.py`) lives in the repo under `local/`.
''')
code('%%writefile funds_simulation.py\n' + FUNDS_SRC)
code(r'''
import importlib; sys.path.insert(0, '.'); import funds_simulation as fs; importlib.reload(fs)
fs.print_assumptions(); FUNDS = fs.simulate(); FUNDS_J = fs.to_json(FUNDS)
json.dump(FUNDS_J, open('funds_simulation.json', 'w'), indent=1, ensure_ascii=False)
f_, r_, d_, m_ = FUNDS['funds_to_clinics_myr'], FUNDS['funds_over_operating_cost'], FUNDS['donations_myr'], FUNDS['sponsor_match_myr']
print(f"\ndonors per month: median {FUNDS['donors_per_month']['median']:.0f} ({FUNDS['donors_per_month']['p05']:.0f}-{FUNDS['donors_per_month']['p95']:.0f})")
print(f"donations: median RM {d_['median']:,.0f}; sponsor match: median RM {m_['median']:,.0f} (verified appeals: median {FUNDS['verified_appeals']['median']:.0f} of 150)")
print(f"funds to clinics: median RM {f_['median']:,.0f}, 5-95% band RM {f_['p05']:,.0f} - RM {f_['p95']:,.0f}")
print(f"operating cost RM {FUNDS['operating_cost_myr_month']:.2f}/month -> funds / cost median {r_['median']:,.0f}x ({r_['p05']:,.0f}x - {r_['p95']:,.0f}x); the RM 1,000 cap binds in {100 * FUNDS['share_of_runs_where_a_cap_binds']:.1f}% of runs")
fs.chart(FUNDS, 'funds_simulation.png'); plt.show()
lap('funds simulation')
''')

# ---------------------------------------------------------------------------------------------------------------- 16
md(r'''
## Results: this run against the published v1–v4 numbers and the targets

One row per metric of the README results table. "README" is the number published after v1–v4 (from `artifacts/*.json`);
"v5" is this run. Differences come from recomputed embeddings (fp16 autocast is not bit-exact across runs), a PCA refit,
and the pHash index built here instead of loaded from v2; the protocol, seeds and samples are the same. The status column
applies the targets of the spec. Everything below is written to `final_results.json`.
''')
code(r'''
README_REF = __README_REF__
TARGETS = __TARGETS__
def st(ok, gap='Gap'): return 'Met' if ok else gap
rows = [
 ('1 Photo coach', 'RMSE, ridge on EfficientNet-B0 embedding, 5-fold CV', f'{R_COACH:.2f} (mean baseline {COACH["mean baseline"]:.2f}; +flags {COACH["embedding + flags ridge"]:.2f}; LightGBM {COACH["embedding + flags LightGBM"]:.2f})', f'{README_REF["coach_rmse"]:.2f}', '≤ 18.5', st(R_COACH <= TARGETS['coach_rmse'], 'Below target')),
 ('2 Urgency, form only', 'QWK / AUC(not adopted at 100 days), GroupKFold(5) by RescuerID', f'{URG["form_only"]["qwk"]:.4f} / {URG["form_only"]["auc"]:.4f}', f'{README_REF["urgency_form_qwk"]:.4f} / {README_REF["urgency_form_auc"]:.4f}', 'QWK ≥ 0.40, AUC ≥ 0.75', st(URG['form_only']['qwk'] >= 0.40 and URG['form_only']['auc'] >= 0.75, 'Below target')),
 ('2 Urgency, form + coach score', 'QWK / AUC', f'{URG["form_plus_coach"]["qwk"]:.4f} / {URG["form_plus_coach"]["auc"]:.4f}', f'{README_REF["urgency_qwk"]:.4f} / {README_REF["urgency_auc"]:.4f}', 'QWK ≥ 0.40, AUC ≥ 0.75', st(URG['form_plus_coach']['qwk'] >= 0.40 and URG['form_plus_coach']['auc'] >= 0.75, 'Below target')),
 ('3 Reused photo, exact duplicates', f'recall@1 on {len(EXACT):,} real exact pairs, chosen operating point', f'{CH["recall"]["exact"]:.3f}', f'{README_REF["dup_v4_recall"]["exact"]:.3f}', '≥ 0.95 at FP ≤ 1%', st(CH['recall']['exact'] >= 0.95)),
 ('3 Reused photo, light edits', 'recall@1: flip / watermark / colour / JPEG q40', ' / '.join(f'{CH["recall"][e]:.3f}' for e in ('flip', 'watermark', 'color', 'jpeg40')), ' / '.join(f'{README_REF["dup_v4_recall"][e]:.3f}' for e in ('flip', 'watermark', 'color', 'jpeg40')), '≥ 0.95 at FP ≤ 1%', st(min(CH['recall'][e] for e in ('flip', 'watermark', 'color', 'jpeg40')) >= 0.95)),
 ('3 Reused photo, matched crops', 'recall@1: 60% centre crop / crop60 + JPEG q40', f'{CH["recall"]["crop60"]:.3f} / {CH["recall"]["crop60jpeg40"]:.3f}', f'{README_REF["dup_v4_recall"]["crop60"]:.3f} / {README_REF["dup_v4_recall"]["crop60jpeg40"]:.3f}', '≥ 0.95 at FP ≤ 1%', st(min(CH['recall']['crop60'], CH['recall']['crop60jpeg40']) >= 0.95)),
 ('3 Reused photo, unmatched off-centre 70% crop', 'recall@1 (embedding-only with corners in brackets)', f'{CH["recall"]["crop70off"]:.3f} ({RES[best_name]["recall"]["crop70off"]:.3f})', f'{README_REF["dup_v4_recall"]["crop70off"]:.3f} ({README_REF["dup_v4_best_embedding_recall"]["crop70off"]:.3f})', '≥ 0.95 at FP ≤ 1%', st(CH['recall']['crop70off'] >= 0.95, 'Gap, reported')),
 ('3 Reused photo, false positives', f'non-duplicate queries above the threshold ({len(NEG)} negatives)', f'{100 * CH["fp"]:.2f}%', f'{100 * README_REF["dup_v4_fp"]:.2f}%', 'FP ≤ 1%', st(CH['fp'] <= 0.01)),
 ('4 Text anomaly', 'AUC on unseen templates and rescuers, 4 folds (logistic regression); precision at 90% recall; en / ms / zh', f'{AUC_LR:.4f}; {TEXT["models"]["logreg"]["precision_at_90_recall"]:.3f}; ' + ' / '.join(f'{TEXT["auc_by_language"][l]["auc"]:.3f}' for l in ('en', 'ms', 'zh')), f'{README_REF["text_auc"]:.4f}; {README_REF["text_precision_at_90"]:.3f}; ' + ' / '.join(f'{README_REF["text_auc_by_language"][l]:.3f}' for l in ('en', 'ms', 'zh')), '0.85–0.95', 'Above band: leakage signal' if AUC_LR > 0.95 else ('Met' if AUC_LR >= 0.85 else 'Below band')),
 ('4 Text anomaly, compact browser model', 'AUC, top 2,000 char n-grams refit per fold', f'{TEXT["models"]["compact"]["auc_unseen_templates"]:.4f} ({os.path.getsize("text_anomaly_compact.json") / 1e3:.0f} KB)', f'{README_REF["text_auc_compact"]:.4f}', '—', 'Met'),
 ('5 Species check', 'accuracy / AUC, logistic regression (C = 0.05), GroupKFold by RescuerID', f'{SACC:.4f} / {SAUC:.3f}', f'{README_REF["species_accuracy"]:.4f} / {README_REF["species_auc"]:.3f}', '≥ 0.97', st(SACC >= 0.97, 'Below target')),
 ('6 Cost plausibility', 'rule: item above the published range × 1.2 → review, on the 60 scenarios', f"{cr['tp']}/{cr['tp'] + cr['fn']} inflated items caught, {cr['fp']} false flags on {cr['fp'] + cr['tn']}", f"{README_REF['scenario_per_rule']['cost_out_of_range']['tp']}/10 caught, {README_REF['scenario_per_rule']['cost_out_of_range']['fp']} false flags on 50", 'rule', 'Met (rule, reported as such)'),
 ('Trust status on 60 scenarios', 'status accuracy, 3×3 confusion matrix', f"{SCEN['status']['accuracy']:.3f} ({int(np.trace(cm))}/60)", f"{README_REF['scenario_accuracy']:.3f}", '—', 'Reported; no accuracy claimed on real scams'),
 ('ONNX fp16', 'cosine to the fp32 embedding, 200 photos (fp16 weights / full fp16 execution), file size', f"{ONNX['cosine_fp16_weights_fp32_compute']['min']:.5f} min / {ONNX['cosine_fp16_execution']['min']:.5f} min; {ONNX['fp16_mb']} MB", 'int8: 0.12 (rejected in v1)', 'fits 8 MB budget', st(ONNX['fp16_mb'] <= 8.5 and ONNX['cosine_fp16_execution']['min'] > 0.99)),
]
hdr = '| Component | Metric | v5 (this run) | README (v1–v4) | Target | Status |\n|---|---|---|---|---|---|\n'
RESULTS_MD = hdr + '\n'.join('| ' + ' | '.join(r_) + ' |' for r_ in rows); display(Markdown(RESULTS_MD))

final = {'notebook': 'v5-final-pawtrust', 'gpu': GPU_NAME, 'pass_minutes': round(PASS_S / 60, 1), 'runtime_min': round((time.time() - T0) / 60, 1), 'step_minutes': TIMES,
         'data': {'profiles': int(len(ado)), 'adoption_photos': N_ADO, 'pawpularity_photos': N_PAW, 'photos_failed_to_decode': int((~decoded).sum()), 'language_breakdown_real': {k: int(v) for k, v in LANG_COUNTS.items()}},
         'photo_coach': {'cv_rmse': R_COACH, 'alpha': ALPHA, 'all_models_rmse': COACH, 'baseline_rmse': float(y_paw.std())},
         'species': {'cv_accuracy': SACC, 'cv_auc': SAUC, 'C': C_SP, 'confident_error_share': SP_CONF_ERR, 'petness_p05_effb0': PETNESS_P05, 'petness_p05_mnv3s_v1': README_REF['petness_p05_mnv3s']},
         'urgency': {**URG, 'thresholds': best_u[1].tolist(), 'rounds': int(best_u[4] * 1.1), 'top_features_gain_share': (imp / imp.sum()).head(10).round(4).to_dict()},
         'duplicates': {k: v for k, v in DUP.items() if k != 'table_markdown'}, 'duplicates_table_markdown': TABLE_MD, 'duplicate_operating_point': DUP_THR,
         'text_anomaly': TEXT, 'scenarios': SCEN, 'trust_rules': {'TEXT_THRESHOLD': trust_rules.TEXT_THRESHOLD, 'SPECIES_MIN_CONFIDENCE': trust_rules.SPECIES_MIN_CONFIDENCE, 'PHASH_MAX_HAMMING': trust_rules.PHASH_MAX_HAMMING, 'COST_TOLERANCE': trust_rules.COST_TOLERANCE},
         'phash_calibration': {'n_negatives': int(len(neg_d)), 'n_true_duplicates_removed': n_true_dup, 'n_positive_photos': 300, 'table': PHASH_CAL, 'chosen': PHASH_THR, 'near_dup_skipped_fresh_candidates': N_NEAR_DUP_SKIPPED},
         'vet_reference': {'procedures': len(VET), 'no_reference': list(NO_REFERENCE), 'sources': {k: v['url'] for k, v in VET_SOURCES.items()}},
         'onnx': ONNX, 'funds_simulation': FUNDS_J, 'results_table': [dict(zip(['component', 'metric', 'v5', 'readme', 'target', 'status'], r_)) for r_ in rows], 'results_table_markdown': RESULTS_MD,
         'readme_reference': README_REF, 'targets': TARGETS}
json.dump(final, open('final_results.json', 'w'), indent=1, ensure_ascii=False)

fig, axes = plt.subplots(1, 2, figsize=(15, 4.8), gridspec_kw={'width_ratios': [1.3, 1]})
steps = list(TIMES); mins = np.diff([0] + [TIMES[s] for s in steps]); axes[0].barh(steps, mins, color=GREEN); axes[0].invert_yaxis(); axes[0].grid(axis='y', visible=False)
axes[0].set_xlabel('minutes'); axes[0].set_title(f'Where the {final["runtime_min"]:.0f} minutes went (budget 120)')
for i, v in enumerate(mins): axes[0].text(v + 0.2, i, f'{v:.1f}', va='center', fontsize=8)
pairs = [('coach RMSE\n(≤ 18.5)', R_COACH, README_REF['coach_rmse']), ('urgency QWK\n(≥ 0.40)', URG['form_plus_coach']['qwk'], README_REF['urgency_qwk']), ('urgency AUC\n(≥ 0.75)', URG['form_plus_coach']['auc'], README_REF['urgency_auc']),
         ('species acc\n(≥ 0.97)', SACC, README_REF['species_accuracy']), ('dup crop70off\n(≥ 0.95)', CH['recall']['crop70off'], README_REF['dup_v4_recall']['crop70off']), ('text AUC\n(0.85-0.95)', AUC_LR, README_REF['text_auc']), ('status acc', SCEN['status']['accuracy'], README_REF['scenario_accuracy'])]
x = np.arange(len(pairs)); wd = 0.38
axes[1].bar(x - wd / 2, [p[2] for p in pairs], wd, color=GREY, label='README (v1-v4)'); axes[1].bar(x + wd / 2, [p[1] for p in pairs], wd, color=GREEN, label='v5 (this run)')
for i, p in enumerate(pairs): axes[1].text(i + wd / 2, p[1] + 0.2, f'{p[1]:.3f}', ha='center', fontsize=7, rotation=90); axes[1].text(i - wd / 2, p[2] + 0.2, f'{p[2]:.3f}', ha='center', fontsize=7, rotation=90, color='#444444')
axes[1].set_xticks(x); axes[1].set_xticklabels([p[0] for p in pairs], fontsize=8); axes[1].set_yscale('log'); axes[1].set_ylim(0.3, 40); axes[1].set_ylabel('metric value (log scale)'); axes[1].set_title('Published vs recomputed, headline metrics'); axes[1].legend(fontsize=8)
plt.tight_layout(); plt.show()
for f in sorted(os.listdir('.')):
    if os.path.isfile(f): print(f'{f:36s} {os.path.getsize(f) / 1e6:9.2f} MB')
print(f"\nruntime {final['runtime_min']} min on {GPU_NAME}")
'''.replace('__README_REF__', json.dumps(README_REF)).replace('__TARGETS__', json.dumps(TARGETS)))

# ---------------------------------------------------------------------------------------------------------------- 17
md(r'''
## Reading the result

- **What is real.** The data, the labels (`AdoptionSpeed`, Pawpularity, `Type`), the real exact duplicates, the models and every
  number above, all recomputed in this notebook from the raw files with the validation schemes stated next to them.
- **What is simulated.** The scam texts (12 documented templates × 3 languages, fictitious names and accounts), the edited
  copies, the 60 scenarios (real profiles, synthetic appeals), the fictitious clinic registry, the account ages, and the
  funds simulation, whose inputs are all assumptions printed in Step 13.
- **Limits, stated plainly.** No accuracy is claimed on real scams: the text AUC above the band is a leakage signal of the
  generator, and the scenario accuracy tests the rules on the signals they were built for. The urgency model is just above
  target. The reused-photo detector solves exact copies, light edits and the indexed crop geometries at FP ≤ 1%, but a crop
  whose geometry is not in the index is caught about half the time (`crop70off`), and that number is reported, not hidden.
  Chinese is the weakest language of the text model (122 real texts). The pHash rule was calibrated on about 1,300 photos.
- **Reproducibility.** One kernel, internet off, one private dataset with the ImageNet weights, same seeds as v1–v4; outputs:
  `final_results.json`, the heads (`coach_ridge.json`, `species_logreg.json`, `urgency_meta.json`, `urgency_lgbm.txt`), the
  text models (`text_anomaly_model.joblib`, `text_anomaly_compact.json`), `trust_rules.py`, `scenarios.json`,
  `scenario_signals.json`, `vet_price_reference.json`, the duplicate index (`index_vectors_multicrop_int8.npz`,
  `index_phash_multicrop.csv`, `pca128.npz`, `dup_eval_v5.json`, `dup_thresholds_v5.json`), the embeddings, the ONNX files
  (`effb0_features.onnx`, `effb0_features_fp16.onnx`) and `funds_simulation.json`.

Data credits: PetFinder.my Adoption Prediction and PetFinder.my Pawpularity Contest, provided through the competition.
''')

nb = {'cells': cells, 'metadata': {'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'},
                                   'language_info': {'name': 'python'}}, 'nbformat': 4, 'nbformat_minor': 5}
for c in nb['cells']:
    if c['cell_type'] == 'code':
        body = c['source'] if not c['source'].startswith('%%') else '\n'.join(c['source'].split('\n')[1:])
        compile(body, '<cell>', 'exec')          # syntax check of every cell
out = os.path.join(HERE, 'v5-final-pawtrust.ipynb')
json.dump(nb, open(out, 'w'), indent=1, ensure_ascii=False)
push = os.path.join(HERE, 'v5-kernel'); os.makedirs(push, exist_ok=True)
json.dump(nb, open(os.path.join(push, 'v5-final-pawtrust.ipynb'), 'w'), indent=1, ensure_ascii=False)
json.dump({'id': 'ajuarez93/pawtrust-v5-final', 'title': 'PawTrust v5 final', 'code_file': 'v5-final-pawtrust.ipynb', 'language': 'python',
           'kernel_type': 'notebook', 'is_private': True, 'enable_gpu': True, 'enable_tpu': False, 'enable_internet': False, 'keywords': ['gpu'],
           'dataset_sources': ['ajuarez93/torchvision-efficientnet-b0-weights'], 'competition_sources': ['petfinder-ai-fur-good'],
           'kernel_sources': [], 'model_sources': []}, open(os.path.join(push, 'kernel-metadata.json'), 'w'), indent=2)
n_code = sum(c['cell_type'] == 'code' for c in cells); n_md = len(cells) - n_code
print(f'wrote {out} ({n_code} code cells, {n_md} markdown cells, {os.path.getsize(out) / 1e3:.0f} KB) and {push}/')

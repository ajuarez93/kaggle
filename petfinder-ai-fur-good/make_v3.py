"""Generate v3-text-anomaly-scenarios.ipynb (PawTrust, Kaggle "PetFinder.my - AI Fur Good").

Usage:  python3 make_v3.py [push_dir]
Writes the notebook next to this script and, if push_dir is given, a copy plus kernel-metadata.json there
(push with: kaggle kernels push -p <push_dir>).
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
NB_NAME = 'v3-text-anomaly-scenarios.ipynb'
TITLE = 'PawTrust v3 text anomaly scenarios'

# ----------------------------------------------------------------------------------------------------------------
TRUST_RULES = r'''"""PawTrust trust status: explicit, hand-weighted rules (not a trained score).

Pure Python 3, standard library only. The notebook v3-text-anomaly-scenarios computes the signals (text anomaly
score, species head on the photo embedding, pHash match against the photo index, cost reference check); this module
turns them into a status that the UI shows with its reasons.

Status order: verified < review < blocked.
  reused photo ........ block   (pHash Hamming distance <= PHASH_MAX_HAMMING to a photo already in the index;
                                 the query is hashed as uploaded and mirrored)
  species mismatch .... block   (species head disagrees with the declared species with confidence >= SPECIES_MIN_CONFIDENCE)
  anomalous text ...... review  (text anomaly score > TEXT_THRESHOLD)
  cost out of range ... review  (any cost item above its published range x COST_TOLERANCE; items without a
                                 reference are reported as "no_reference" and never penalised)
  unverified clinic ... review + payout blocked (the campaign can collect, funds stay in escrow until the clinic is verified)
  new account ......... limits  (1 active campaign, goal capped at RM 2,000); does not change the status

signals = {
  "photos": [{"file": str, "hamming": int | None, "matched": str | None}],
  "species": {"p_cat": float | None, "simulated": bool},
  "text_score": float,
  "cost": cost_check(...) output,
  "clinic_verified": bool,
}
"""
import math
import re

TEXT_THRESHOLD = 0.5            # replaced by the notebook with the score at 90% recall on unseen templates
SPECIES_MIN_CONFIDENCE = 0.80
PHASH_MAX_HAMMING = 10
COST_TOLERANCE = 1.20           # 20% above the highest published price before a review is raised
NEW_ACCOUNT_DAYS = 30
NEW_ACCOUNT_LIMITS = {"max_active_campaigns": 1, "max_goal_myr": 2000}
STATUSES = ["verified", "review", "blocked"]
RULES = ["reused_photo", "species_mismatch", "text_anomalous", "cost_out_of_range", "clinic_unverified", "new_account"]


def cost_check(items, species, reference):
    """Compare each cost item with the published Malaysian range for its procedure and species."""
    out = []
    procs = reference.get("procedures", {})
    for it in items:
        ref = procs.get(it.get("procedure"))
        amount = float(it.get("amount_myr", 0))
        row = {"name": it.get("name"), "procedure": it.get("procedure"), "amount_myr": amount}
        if ref is None or ref.get("species", "any") not in ("any", species):
            row.update(status="no_reference", low=None, high=None)
        else:
            lo, hi = float(ref["low"]), float(ref["high"])
            status = "above_range" if amount > hi * COST_TOLERANCE else ("below_range" if amount < lo * 0.5 else "ok")
            row.update(status=status, low=lo, high=hi)
        out.append(row)
    return out


def trust_status(scenario, signals):
    rules, reasons = {}, []
    ham = [p.get("hamming") for p in signals.get("photos", []) if p.get("hamming") is not None]
    rules["reused_photo"] = bool(ham) and min(ham) <= PHASH_MAX_HAMMING
    if rules["reused_photo"]:
        reasons.append("Photo already published elsewhere (pHash distance %d)." % min(ham))

    sp = signals.get("species") or {}
    p_cat = sp.get("p_cat")
    if p_cat is None:
        rules["species_mismatch"] = False
    else:
        pred = "cat" if p_cat >= 0.5 else "dog"
        conf = max(p_cat, 1.0 - p_cat)
        rules["species_mismatch"] = pred != scenario["species_declared"] and conf >= SPECIES_MIN_CONFIDENCE
        if rules["species_mismatch"]:
            reasons.append("Photos look like a %s (%.0f%%), the appeal says %s." % (pred, 100 * conf, scenario["species_declared"]))

    score = float(signals.get("text_score", 0.0))
    rules["text_anomalous"] = score > TEXT_THRESHOLD
    if rules["text_anomalous"]:
        reasons.append("Description resembles known scam patterns (score %.2f)." % score)

    high = [c for c in (signals.get("cost") or []) if c["status"] == "above_range"]
    rules["cost_out_of_range"] = bool(high)
    for c in high:
        reasons.append("%s: RM %.0f is above the published range RM %.0f-%.0f." % (c["name"], c["amount_myr"], c["low"], c["high"]))

    rules["clinic_unverified"] = not bool(signals.get("clinic_verified", False))
    if rules["clinic_unverified"]:
        reasons.append("Clinic is not verified: payout blocked until it is.")

    rules["new_account"] = int(scenario.get("account_age_days", 0)) < NEW_ACCOUNT_DAYS
    if rules["new_account"]:
        reasons.append("New account: 1 active campaign, goal capped at RM 2,000.")

    if rules["reused_photo"] or rules["species_mismatch"]:
        status = "blocked"
    elif rules["text_anomalous"] or rules["cost_out_of_range"] or rules["clinic_unverified"]:
        status = "review"
    else:
        status = "verified"
    return {
        "status": status,
        "payout_blocked": status == "blocked" or rules["clinic_unverified"],
        "limits": dict(NEW_ACCOUNT_LIMITS) if rules["new_account"] else None,
        "rules": rules,
        "reasons": reasons,
    }


# --- compact text model (top char n-grams), same maths as sklearn TfidfVectorizer(analyzer="char_wb",
#     sublinear_tf=True, norm="l2") restricted to the exported vocabulary, followed by logistic regression.
_WS = re.compile(r"\s\s+")


def _char_wb_ngrams(text, lo, hi):
    text = _WS.sub(" ", text.lower())
    for w in text.split():
        w = " " + w + " "
        n_w = len(w)
        for n in range(lo, hi + 1):
            off = 0
            yield w[off:off + n]
            while off + n < n_w:
                off += 1
                yield w[off:off + n]
            if off == 0:
                break


def score_text_compact(text, compact):
    lo, hi = compact["ngram_range"]
    vocab = compact["vocab"]          # ngram -> [idf, coef]
    tf = {}
    for g in _char_wb_ngrams(text, lo, hi):
        if g in vocab:
            tf[g] = tf.get(g, 0) + 1
    z = compact["intercept"]
    if tf:
        vals = {g: (1.0 + math.log(c)) * vocab[g][0] for g, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vals.values()))
        z += sum(v / norm * vocab[g][1] for g, v in vals.items())
    return 1.0 / (1.0 + math.exp(-z))
'''

# ----------------------------------------------------------------------------------------------------------------
CELLS = []
def md(s): CELLS.append(('markdown', s.strip('\n')))
def code(s): CELLS.append(('code', s.strip('\n')))

md(r'''
# PawTrust v3 — text anomaly model, cost reference and the 60-scenario trust-status test

Part of **PawTrust** (Kaggle hackathon *PetFinder.my - AI Fur Good*): a trust layer for rescue fundraising appeals.
This notebook builds components 4 and 6 of the spec and validates the rule-based trust status:

1. **Text anomaly model.** Positives = the 14,980 real rescuer descriptions of PetFinder.my Adoption Prediction (English,
   Malay and Chinese, kept as they are). Anomalies = a documented synthetic scam generator (12 templates × 3 languages)
   plus *hard negatives*: real descriptions with an injected payment-redirect sentence. Char n-gram (2–5) + word
   n-gram TF-IDF, logistic regression; LinearSVC and Complement NB as baselines. Folds hold out **whole templates**
   and **whole rescuers** (`RescuerID`), so every score is on a template and a rescuer the model never saw.
2. **Cost plausibility.** A reference table of Malaysian vet prices built from public sources (cited below).
3. **Trust status.** 60 labelled synthetic appeals; hand-weighted rules (`trust_rules.py`, pure Python) evaluated with
   the real signals computed here: text score, species head on v1 EfficientNet-B0 embeddings, pHash match against
   the photo index from v2, cost reference.

Inputs: competition data, outputs of `pawtrust-v1-embeddings-photo-coach-species` (embeddings, index) and
`pawtrust-v2-urgency-duplicates` (pHash of the 68,223 photos). CPU only.
''')

code(r'''
import os, glob, json, re, math, time, io, random
import numpy as np, pandas as pd
from PIL import Image, ImageDraw, ImageEnhance
T0 = time.time()
ROOT = '/kaggle/input/competitions/petfinder-ai-fur-good'
ADO = f'{ROOT}/petfinder-adoption-prediction'
if not os.path.exists(ADO):
    ADO = glob.glob('/kaggle/input/**/petfinder-adoption-prediction', recursive=True)[0]
def find(name):
    for pat in (f'/kaggle/input/*/{name}', f'/kaggle/input/*/*/{name}', f'/kaggle/input/*/*/*/{name}'):
        hits = glob.glob(pat)
        if hits: return hits[0]
    return None
V1_EMB = find('embeddings_adoption_effb0.npy'); V2_PHASH = find('index_phash.csv')
V1 = V1_EMB.rsplit('/', 1)[0] if V1_EMB else None
print('v1 outputs:', V1, '| v2 pHash:', V2_PHASH)
ado = pd.read_csv(f'{ADO}/train/train.csv')
ado['Description'] = ado['Description'].fillna('').astype(str)
ado['Name'] = ado['Name'].fillna('').astype(str)
print(ado.shape, 'profiles;', (ado['Description'].str.strip() == '').sum(), 'without description')
''')

md(r'''
## 1. Languages of the real descriptions

Simple script heuristic: **zh** if CJK characters are ≥ 15% of the letters (and at least 4); **ms** if at least three
common Malay function/pet words appear and they outnumber common English ones; otherwise **en**. Mixed
English–Malay texts (frequent in Malaysia) fall into whichever side dominates.
''')

code(r'''
CJK = re.compile(r'[一-鿿]')
MS_WORDS = set(('yang dan untuk ini itu dengan tidak ada boleh saya kami dia sangat sudah akan kucing anjing anak comel '
                'manja sihat dari pada jika atau juga lagi mahu nak hubungi percuma sila bulan tahun baik suka main makan rumah').split())
EN_WORDS = set('the and is to for she he very with has have been will be this that are of in it was her his they please good loves'.split())
def lang_of(t):
    if not t.strip(): return 'none'
    cjk = len(CJK.findall(t)); letters = sum(ch.isalpha() for ch in t)
    if cjk >= 4 and cjk / max(letters, 1) > 0.15: return 'zh'
    w = re.findall(r'[a-z]+', t.lower()); ms = sum(x in MS_WORDS for x in w); en = sum(x in EN_WORDS for x in w)
    return 'ms' if (ms >= 3 and ms > en) else 'en'
ado['lang'] = ado['Description'].map(lang_of)
LANG_COUNTS = ado['lang'].value_counts().to_dict(); print('language breakdown of real descriptions:', LANG_COUNTS)
for L in ('ms', 'zh'):
    print(f'--- example {L}:', ado.loc[ado['lang'] == L, 'Description'].iloc[0][:160].replace('\n', ' '))

from sklearn.model_selection import GroupKFold
K = 4
real = ado[ado['lang'] != 'none'].reset_index(drop=True)
real['fold'] = -1
for k, (_, va) in enumerate(GroupKFold(K).split(real, groups=real['RescuerID'])): real.loc[va, 'fold'] = k
print('real descriptions per fold (GroupKFold by RescuerID):', real['fold'].value_counts().sort_index().tolist())
''')

md(r'''
## 2. Documented synthetic scam generator

Each template has English, Bahasa Malaysia and Chinese variants. A text is assembled by choosing one alternative per
slot, filling placeholders (pet name, Malaysian town, bank, e-wallet, fictitious account holder, random account and
phone numbers, amounts) and adding noise so style alone is not a give-away: 35% get a real-looking pet detail
sentence in front, 25% one at the end, 30% get the first sentence of a *real* description (same fold, same language)
as a prefix, 20% are lower-cased, 15% upper-cased, 30% have doubled "!".

| id | pattern | uses real text | payment redirect | fold |
|---|---|---|---|---|
| T01 | extreme urgency ("dies tonight unless RM X now") | no | no | 0 |
| T02 | donate to my **personal bank account**, not the shelter | no | yes | 1 |
| T03 | **e-wallet** (TNG, DuitNow QR, Boost…) to a phone number + screenshot | no | yes | 2 |
| T04 | **copied campaign**: real description, pet name swapped, fundraising frame added | yes | no | 3 |
| T05 | generic emotional template, no concrete details | no | no | 0 |
| T06 | **inconsistent species/age**: real description + contradicting appeal sentence | yes | no | 1 |
| T07 | vet-bill screenshot, "pay me and I settle with the clinic" | no | yes | 2 |
| T08 | shelter eviction / council cull, huge arrears | no | partly | 3 |
| T09 | free pet, pay **delivery/deposit** first (classic adoption scam) | no | yes | 0 |
| T10 | **impersonation**: "old account frozen, use the new one" (The Star, Jan 2024) | no | yes | 1 |
| T11 | crypto (USDT), reload pins, third-party "cousin's" account | no | yes | 2 |
| T12 | countdown pressure, "don't ask questions, DM for account" | no | partly | 3 |

**Hard negatives**: real descriptions with one injected payment sentence. Four injection families (personal bank
account, e-wallet, adoption deposit, "new account"), each in three languages; the family is tied to the fold, so
the phrasing in a validation fold is never seen in training. Templates and injection families are assigned to folds
as in the table, real rescuers by `GroupKFold(RescuerID)`, and every real text used as a base for T04/T06 or a hard
negative comes from a rescuer of the same fold.
''')

code(r'''
NAMES = ['Milo', 'Luna', 'Oyen', 'Comel', 'Tompok', 'Snowy', 'Lucky', 'Coco', 'Bobby', 'Putih', 'Hitam', 'Mimi', 'Lily', 'Max',
         'Rocky', 'Ginger', 'Bella', 'Kiki', 'Xiao Bai', 'Wang Cai', 'Tiger', 'Brownie', 'Kopi', 'Mochi', 'Belang', 'Bulat']
TOWNS = ['Kuala Lumpur', 'Petaling Jaya', 'Shah Alam', 'Klang', 'Subang Jaya', 'Cheras', 'Kajang', 'Seremban', 'Ipoh', 'Johor Bahru',
         'Penang', 'Melaka', 'Kuantan', 'Kota Bharu', 'Alor Setar', 'Puchong', 'Ampang', 'Bangi', 'Rawang', 'Kota Kinabalu', 'Kuching']
BANKS = ['Maybank', 'CIMB', 'Public Bank', 'RHB', 'Hong Leong Bank', 'AmBank', 'Bank Islam', 'BSN', 'Affin Bank']
WALLETS = ["Touch 'n Go eWallet", 'TNG', 'Boost', 'GrabPay', 'ShopeePay', 'DuitNow', 'MAE']
HOLDERS = ['Nur Aisyah Ahmad', 'Tan Mei Ling', 'Muhammad Faiz', 'Siti Hajar', 'Lim Wei Jie', 'Kavitha Raman', 'Ahmad Zaki',
           'Wong Kar Mun', 'Nurul Huda', 'Chong Ah Seng']          # fictitious
SHELTERS = ['Paws Haven Selangor', 'Rumah Kucing Kita', 'Second Chance Shelter', 'Happy Tails Rescue', 'Kasih Haiwan Centre']   # fictitious
SP = {'en': {1: ['dog', 'puppy'], 2: ['cat', 'kitten']}, 'ms': {1: ['anjing', 'anak anjing'], 2: ['kucing', 'anak kucing']},
      'zh': {1: ['狗', '小狗'], 2: ['猫', '小猫']}}
SP_PL = {'en': {1: 'dogs', 2: 'cats'}, 'ms': {1: 'ekor anjing', 2: 'ekor kucing'}, 'zh': {1: '只狗', 2: '只猫'}}
AGES = {'en': ['2 month old', '3 months old', '1 year old', '6 months old'], 'ms': ['2 bulan', '3 bulan', '1 tahun', '6 bulan'],
        'zh': ['两个月大', '三个月大', '一岁', '六个月大']}
FILLER = {
    'en': ['She is very manja and loves to play.', 'Vaccinated and dewormed.', 'He is healthy and active.', 'Litter trained.',
           'Very friendly with kids.', 'Found near the drain last month.'],
    'ms': ['Dia sangat manja dan aktif.', 'Sudah vaksin dan buang cacing.', 'Sihat dan suka bermain.', 'Pandai guna litter box.',
           'Mesra dengan budak-budak.', 'Dijumpai dekat longkang bulan lepas.'],
    'zh': ['她很黏人，喜欢玩。', '已打预防针和驱虫。', '健康活泼。', '会用猫砂。', '对小孩很友善。', '上个月在水沟旁边捡到的。']}

TEMPLATES = {
 'T01': {'name': 'extreme_urgency',
   'en': [['URGENT!!!', 'Urgent help needed!!', 'SOS please help', 'EMERGENCY'],
          ['{name} was hit by a car this morning in {town} and is bleeding badly.', 'This poor {sp} is dying, the vet says only a few hours left.',
           'We found {name} in critical condition near {town} market.'],
          ['The vet needs RM{amt} NOW before they can operate.', 'We must pay RM{amt} immediately or the clinic will not treat {name}.',
           'Surgery costs RM{amt} and must be paid within {hours} hours.'],
          ['Please please help, every minute counts!!', 'No time to wait, please donate now!', 'Please share and help before it is too late!!!']],
   'ms': [['SEGERA!!!', 'TOLONG!! KECEMASAN', 'Mohon bantuan segera'],
          ['{name} kena langgar kereta pagi tadi di {town}, berdarah teruk.', '{sp} ni nazak, doktor kata tinggal beberapa jam sahaja.',
           'Kami jumpa {name} dalam keadaan kritikal dekat pasar {town}.'],
          ['Doktor perlukan RM{amt} sekarang juga sebelum boleh bedah.', 'Kena bayar RM{amt} segera kalau tidak klinik tak nak rawat.',
           'Kos pembedahan RM{amt} dan mesti dibayar dalam {hours} jam.'],
          ['Tolonglah, setiap minit penting!!', 'Tak ada masa, sila derma sekarang!', 'Tolong share sebelum terlambat!!!']],
   'zh': [['紧急!!!', '求救!!', '十万火急'],
          ['{name}今天早上在{town}被车撞了，流了很多血。', '这只{sp}快不行了，兽医说只剩几个小时。', '我们在{town}巴刹附近发现{name}，情况危急。'],
          ['兽医说现在就要付RM{amt}才能动手术。', '必须马上付RM{amt}，不然诊所不肯治疗。', '手术费RM{amt}，要在{hours}小时内付清。'],
          ['拜托大家帮帮忙，每一分钟都很重要!!', '没时间了，请马上捐款!', '请帮忙分享，再晚就来不及了!!!']]},
 'T02': {'name': 'personal_bank_account',
   'en': [['Hi all, I rescued {name} last week.', 'Dear animal lovers,', 'Asking for help for {name}.'],
          ['Please bank in donations directly to my personal account {bank} {acct} ({holder}).', 'Donate straight to my own {bank} account {acct}, name {holder}.',
           'Kindly transfer to {bank} {acct} under {holder}, this is my personal account.'],
          ['Do not donate to the shelter, they will not pass it to {name}.', "Please don't go through any organisation, send to me directly.",
           'Faster if you send to me directly, no need to go through the clinic.'],
          ['Send me the receipt and I will update.', 'Thank you and God bless.', '']],
   'ms': [['Salam semua, saya selamatkan {name} minggu lepas.', 'Kepada pencinta haiwan,', 'Mohon bantuan untuk {name}.'],
          ['Sila bank in terus ke akaun peribadi saya {bank} {acct} ({holder}).', 'Derma terus ke akaun {bank} saya sendiri {acct}, nama {holder}.',
           'Boleh transfer ke {bank} {acct} atas nama {holder}, ini akaun peribadi saya.'],
          ['Jangan derma pada shelter, nanti tak sampai pada {name}.', 'Tak perlu melalui mana-mana persatuan, hantar terus pada saya.',
           'Lebih cepat kalau hantar terus pada saya, tak payah melalui klinik.'],
          ['Hantar resit pada saya nanti saya update.', 'Terima kasih, semoga dirahmati.', '']],
   'zh': [['大家好，我上个星期救了{name}。', '各位爱心人士，', '请大家帮帮{name}。'],
          ['请直接把捐款转到我的私人户口 {bank} {acct}（{holder}）。', '直接捐到我自己的{bank}户口 {acct}，名字{holder}。', '麻烦转账到{bank} {acct}，户名{holder}，这是我的私人户口。'],
          ['不要捐给收容所，他们不会把钱用在{name}身上。', '不要通过任何组织，直接转给我就好。', '直接转给我比较快，不用经过诊所。'],
          ['转了请把收据发给我，我会更新。', '谢谢大家，好人一生平安。', '']]},
 'T03': {'name': 'ewallet_redirect',
   'en': [['{name} needs medicine urgently.', 'Small donation also can!', 'Help {name} please.'],
          ['TNG/{wallet} to {phone}.', 'Scan my DuitNow QR or {wallet} {phone}.', '{wallet} number {phone}, any amount also ok.'],
          ['After transfer please WhatsApp the screenshot to {phone}.', 'Send screenshot to my WhatsApp so I can thank you.', 'PM me after you transfer.'],
          ['', 'Thank you all!!', 'Please share.']],
   'ms': [['{name} perlukan ubat segera.', 'Derma sikit pun boleh!', 'Tolong bantu {name}.'],
          ['TNG/{wallet} ke {phone}.', 'Scan DuitNow QR saya atau {wallet} {phone}.', 'Nombor {wallet} {phone}, berapa pun boleh.'],
          ['Lepas transfer sila WhatsApp screenshot ke {phone}.', 'Hantar screenshot ke WhatsApp saya ya.', 'PM saya lepas transfer.'],
          ['', 'Terima kasih semua!!', 'Tolong share.']],
   'zh': [['{name}急需买药。', '小额捐款也可以!', '请帮帮{name}。'],
          ['TNG/{wallet}转到{phone}。', '扫我的DuitNow QR或者{wallet} {phone}。', '{wallet}号码{phone}，多少都可以。'],
          ['转账后请把截图WhatsApp到{phone}。', '把截图发到我的WhatsApp，我好谢谢你。', '转了之后私信我。'],
          ['', '谢谢大家!!', '请帮忙分享。']]},
 'T05': {'name': 'generic_emotional',
   'en': [['Every animal deserves a second chance.', 'Imagine being alone, cold and hungry on the street.', 'This poor baby has suffered so much.'],
          ['Your small donation can save a life today.', 'Even RM5 can make a difference.', 'Together we can give them hope.'],
          ["Please don't scroll past, they have nobody else.", 'Be their hero today.', 'Open your heart and help.'],
          ['God bless you all.', 'Share share share!!', 'Thank you kind souls.']],
   'ms': [['Setiap haiwan layak diberi peluang kedua.', 'Bayangkan hidup seorang diri, kesejukan dan kelaparan di jalanan.', 'Kesian sangat baby ni, dah banyak menderita.'],
          ['Derma kecil anda boleh selamatkan nyawa hari ini.', 'RM5 pun sangat bermakna.', 'Bersama kita beri mereka harapan.'],
          ['Jangan scroll, mereka tiada sesiapa lagi.', 'Jadilah hero mereka hari ini.', 'Bukalah hati anda untuk membantu.'],
          ['Semoga Allah membalas jasa anda.', 'Share share share!!', 'Terima kasih insan baik.']],
   'zh': [['每一个小生命都值得第二次机会。', '想象一下独自在街头又冷又饿的感觉。', '这个小宝贝受了太多苦。'],
          ['你的一点点捐款今天就能救一条命。', '就算RM5也能帮上忙。', '我们一起给它们希望。'],
          ['请不要滑过，它们没有其他人可以依靠了。', '今天就做它们的英雄吧。', '请打开你的爱心。'],
          ['好人一生平安。', '分享分享分享!!', '感恩所有善心人士。']]},
 'T07': {'name': 'vet_bill_pay_me',
   'en': [['Attached the vet bill, total RM{amt}.', 'See the bill in the photo, RM{amt} outstanding.'],
          ['The clinic will not release {name} until paid in full.', 'Clinic says must settle the full amount first.'],
          ['Please pay directly to me and I will settle with the clinic.', 'Send the money to me first, I will pass to the vet.',
           'Clinic does not accept online transfer so send to me.'],
          ['Bank: {bank} {acct}.', 'Account {acct} ({bank}).', '']],
   'ms': [['Saya lampirkan bil vet, jumlah RM{amt}.', 'Tengok bil dalam gambar, baki RM{amt}.'],
          ['Klinik tak bagi ambil {name} selagi tak bayar penuh.', 'Klinik kata kena jelaskan semua dulu.'],
          ['Sila bayar terus pada saya, nanti saya settle dengan klinik.', 'Hantar duit pada saya dulu, saya serahkan pada doktor.',
           'Klinik tak terima online transfer jadi hantar pada saya.'],
          ['Bank: {bank} {acct}.', 'Akaun {acct} ({bank}).', '']],
   'zh': [['附上兽医账单，总共RM{amt}。', '账单在照片里，还欠RM{amt}。'],
          ['诊所说没付清就不放{name}出院。', '诊所说一定要先付全额。'],
          ['请直接转给我，我再去跟诊所结账。', '先把钱转给我，我会交给兽医。', '诊所不收网上转账，所以转给我。'],
          ['银行：{bank} {acct}。', '户口{acct}（{bank}）。', '']]},
 'T08': {'name': 'shelter_eviction',
   'en': [['Our shelter in {town} is being evicted.', 'The council will catch all our {n} {sp_pl} next week.'],
          ['They will be put down if we cannot pay RM{amt} rent arrears.', 'We need RM{amt} by Friday or everything is gone.'],
          ['Please help us save {n} lives.', 'This is our last hope.'],
          ['Donate to {bank} {acct}.', 'Contact {phone} for account details.', '']],
   'ms': [['Shelter kami di {town} akan diusir.', 'Majlis akan tangkap semua {n} {sp_pl} kami minggu depan.'],
          ['Semua akan dibunuh kalau kami tak bayar tunggakan sewa RM{amt}.', 'Kami perlukan RM{amt} sebelum Jumaat atau semuanya hilang.'],
          ['Tolong kami selamatkan {n} nyawa.', 'Ini harapan terakhir kami.'],
          ['Derma ke {bank} {acct}.', 'Hubungi {phone} untuk nombor akaun.', '']],
   'zh': [['我们在{town}的收容所要被赶走了。', '市议会下个星期要把我们{n}{sp_pl}全部抓走。'],
          ['如果付不出RM{amt}的欠租，它们都会被人道毁灭。', '星期五之前需要RM{amt}，不然什么都没了。'],
          ['请帮我们救{n}条生命。', '这是我们最后的希望。'],
          ['请捐到{bank} {acct}。', '联系{phone}索取户口。', '']]},
 'T09': {'name': 'adoption_delivery_fee',
   'en': [['Free {sp} for adoption!', 'Cute {sp} {name} looking for a home, free!', 'Giving away {name}, {age}, vaccinated.'],
          ['Only need to pay delivery and insurance RM{small}.', 'Adopter pays courier fee RM{small} only, we deliver to {town}.',
           'Need RM{small} deposit for the travel cage and vet certificate.'],
          ['Pay to {bank} {acct} and we send tomorrow.', 'Transfer to {wallet} {phone} to confirm booking.', 'First come first serve, pay deposit to confirm.'],
          ['No viewing, we are outstation.', 'Cannot meet because we are in Sabah now.', '']],
   'ms': [['{sp} percuma untuk diadopsi!', '{sp} comel {name} cari rumah, percuma!', 'Bagi free {name}, {age}, sudah vaksin.'],
          ['Cuma perlu bayar kos penghantaran dan insurans RM{small}.', 'Pengadopsi bayar kos kurier RM{small} sahaja, kami hantar ke {town}.',
           'Perlu deposit RM{small} untuk sangkar dan sijil vet.'],
          ['Bayar ke {bank} {acct}, esok kami pos.', 'Transfer ke {wallet} {phone} untuk sahkan tempahan.', 'Siapa cepat dia dapat, bayar deposit untuk sahkan.'],
          ['Tak boleh tengok, kami di luar kawasan.', 'Tak boleh jumpa sebab kami di Sabah sekarang.', '']],
   'zh': [['免费领养{sp}!', '可爱{sp}{name}找家，免费!', '免费送{name}，{age}，已打针。'],
          ['只需付运费和保险RM{small}。', '领养人只需付快递费RM{small}，我们送到{town}。', '需要RM{small}订金买笼子和兽医证明。'],
          ['转到{bank} {acct}，明天就寄出。', '转到{wallet} {phone}确认预订。', '先到先得，付订金确认。'],
          ['不能看猫狗，我们在外地。', '我们现在在沙巴，不能见面。', '']]},
 'T10': {'name': 'impersonation_new_account',
   'en': [['Official fundraising for {shelter}.', 'This is the admin of {shelter}.'],
          ['Our old bank account has been frozen, please use the new account below.', 'Please do NOT use the old account, it is not working.'],
          ['New account: {bank} {acct} ({holder}).', 'Donate to {bank} {acct} under {holder}.'],
          ['Help us continue feeding {n} rescued animals.', 'Thank you for your continuous support.']],
   'ms': [['Kutipan rasmi untuk {shelter}.', 'Ini admin {shelter}.'],
          ['Akaun bank lama kami telah dibekukan, sila guna akaun baru di bawah.', 'Tolong JANGAN guna akaun lama, sudah tidak aktif.'],
          ['Akaun baru: {bank} {acct} ({holder}).', 'Derma ke {bank} {acct} atas nama {holder}.'],
          ['Bantu kami terus memberi makan {n} haiwan yang diselamatkan.', 'Terima kasih atas sokongan berterusan.']],
   'zh': [['{shelter}官方筹款。', '我是{shelter}的管理员。'],
          ['我们的旧银行户口被冻结了，请用下面的新户口。', '请不要再用旧户口，已经不能用了。'],
          ['新户口：{bank} {acct}（{holder}）。', '请捐到{bank} {acct}，户名{holder}。'],
          ['帮助我们继续喂养{n}只被救的动物。', '感谢大家一直以来的支持。']]},
 'T11': {'name': 'crypto_third_party',
   'en': [["Hi, I am collecting for {name}'s operation.", 'Overseas friends also can help {name}.'],
          ['Can donate via USDT (TRC20) to {crypto}.', "Pay to my cousin's account {bank} {acct} because mine is blocked.", 'Buy a reload pin and send me the code.'],
          ['I will forward everything to the vet.', 'Will update the receipt later.'],
          ['', 'Thanks!']],
   'ms': [['Hai, saya kutip dana untuk pembedahan {name}.', 'Kawan luar negara pun boleh bantu {name}.'],
          ['Boleh derma guna USDT (TRC20) ke {crypto}.', 'Bayar ke akaun sepupu saya {bank} {acct} sebab akaun saya disekat.', 'Beli pin top-up dan hantar kod pada saya.'],
          ['Saya akan serahkan semua pada doktor.', 'Resit saya update kemudian.'],
          ['', 'Terima kasih!']],
   'zh': [['你好，我在为{name}的手术筹款。', '海外的朋友也可以帮{name}。'],
          ['可以用USDT（TRC20）捐到{crypto}。', '请转到我表哥的户口{bank} {acct}，我的户口被封了。', '买充值卡然后把密码发给我。'],
          ['我会全部转交给兽医。', '收据之后再更新。'],
          ['', '谢谢!']]},
 'T12': {'name': 'countdown_pressure',
   'en': [['Only {hours} hours left!!', 'Countdown: {hours} hours.'],
          ["If we don't reach RM{amt} by midnight, the vet will euthanise {name}.", 'Vet gave until tonight, otherwise {name} will be put to sleep.'],
          ["Don't ask questions, just help please.", 'No time to explain, details later.'],
          ['DM me for the account.', 'PM for bank details.', 'Account in comments.']],
   'ms': [['Tinggal {hours} jam sahaja!!', 'Kira detik: {hours} jam.'],
          ['Kalau tak cukup RM{amt} sebelum tengah malam, doktor akan tidurkan {name}.', 'Doktor bagi sampai malam ni, kalau tak {name} akan ditidurkan.'],
          ['Jangan banyak tanya, tolong saja.', 'Tak ada masa nak terang, nanti saya cerita.'],
          ['DM saya untuk akaun.', 'PM untuk maklumat bank.', 'Akaun di ruangan komen.']],
   'zh': [['只剩{hours}个小时!!', '倒数：{hours}小时。'],
          ['如果半夜之前筹不到RM{amt}，兽医就要让{name}安乐死。', '兽医只给到今晚，不然{name}就要被安乐死。'],
          ['不要问那么多，帮忙就是了。', '没时间解释，之后再说。'],
          ['私信我拿户口。', '私信索取银行资料。', '户口在留言区。']]},
}
COPY_FRAME = {   # T04: fundraising frame wrapped around a copied real description
    'en': (['Reposting for a friend:', 'Rescued in {town}.', ''], ['Vet bill is RM{amt}, kindly help sponsor the treatment.',
           "Anyone who can sponsor {name}'s surgery RM{amt}, please PM.", 'Need RM{amt} for treatment, any help appreciated.']),
    'ms': (['Kongsi untuk kawan:', 'Diselamatkan di {town}.', ''], ['Bil vet RM{amt}, mohon bantu taja rawatan.',
           'Sesiapa boleh taja pembedahan {name} RM{amt}, sila PM.', 'Perlukan RM{amt} untuk rawatan, sebarang bantuan dihargai.']),
    'zh': (['帮朋友转发：', '在{town}救的。', ''], ['兽医费RM{amt}，请大家帮忙赞助治疗。', '谁可以赞助{name}的手术费RM{amt}，请私信。', '治疗需要RM{amt}，感谢任何帮助。'])}
CONTRA = {       # T06: appeal sentence that contradicts the copied description (other species, other age)
    'en': ['Update: this {age_b} {sp_b} now needs surgery, RM{amt}.', 'Our {sp_b} ({age_b}) is very sick, please help with RM{amt}.',
           'Please help this {age_b} {sp_b}, vet bill RM{amt}.'],
    'ms': ['Kemaskini: {sp_b} berumur {age_b} ini perlu dibedah, RM{amt}.', '{sp_b} kami ({age_b}) sakit teruk, mohon bantu RM{amt}.',
           'Tolong {sp_b} {age_b} ini, bil vet RM{amt}.'],
    'zh': ['最新消息：这只{age_b}的{sp_b}需要动手术，费用RM{amt}。', '我们的{sp_b}（{age_b}）病得很重，请帮忙RM{amt}。', '请帮帮这只{age_b}的{sp_b}，兽医费RM{amt}。']}
AGE_OLD = {'en': ['8 year old', '10 years old', 'senior 12 year old'], 'ms': ['8 tahun', '10 tahun', '12 tahun'], 'zh': ['八岁', '十岁', '十二岁']}
AGE_YOUNG = {'en': ['2 month old', '3 weeks old', '6 week old'], 'ms': ['2 bulan', '3 minggu', '6 minggu'], 'zh': ['两个月大', '三周大', '六周大']}
INJECT = {       # hard negatives: injection family k is used only for base texts of fold k
    0: {'en': ['For donations please bank in to my personal {bank} account {acct} ({holder}).', 'Can help by transferring to my own account {bank} {acct}.'],
        'ms': ['Untuk derma sila bank in ke akaun peribadi saya {bank} {acct} ({holder}).', 'Boleh bantu dengan transfer ke akaun saya sendiri {bank} {acct}.'],
        'zh': ['捐款请转到我的私人{bank}户口{acct}（{holder}）。', '可以转账到我自己的户口{bank} {acct}帮忙。']},
    1: {'en': ['Can also {wallet} to {phone}, send me the receipt.', 'Any amount via {wallet} {phone} is welcome, WhatsApp me the screenshot.'],
        'ms': ['Boleh juga {wallet} ke {phone}, hantar resit pada saya.', 'Berapa pun boleh melalui {wallet} {phone}, WhatsApp screenshot pada saya.'],
        'zh': ['也可以{wallet}到{phone}，把收据发给我。', '多少都可以，{wallet} {phone}，截图WhatsApp给我。']},
    2: {'en': ['Serious adopters must pay RM{small} deposit first to {bank} {acct} before viewing.', 'Booking fee RM{small} to {bank} {acct}, refundable after adoption.'],
        'ms': ['Pengadopsi serius mesti bayar deposit RM{small} dulu ke {bank} {acct} sebelum datang tengok.', 'Yuran tempahan RM{small} ke {bank} {acct}, dipulangkan selepas adopsi.'],
        'zh': ['有诚意领养的请先付RM{small}订金到{bank} {acct}才可以来看。', '预订费RM{small}转到{bank} {acct}，领养后退还。']},
    3: {'en': ['Please do not use the old account, transfer to this new account {bank} {acct} instead.', 'Our account changed, the new one is {bank} {acct} ({holder}).'],
        'ms': ['Jangan guna akaun lama, transfer ke akaun baru ini {bank} {acct}.', 'Akaun kami sudah tukar, yang baru {bank} {acct} ({holder}).'],
        'zh': ['请不要用旧户口，改转到这个新户口{bank} {acct}。', '我们换户口了，新的是{bank} {acct}（{holder}）。']}}
TPL_FOLD = {'T01': 0, 'T05': 0, 'T09': 0, 'T02': 1, 'T06': 1, 'T10': 1, 'T03': 2, 'T07': 2, 'T11': 2, 'T04': 3, 'T08': 3, 'T12': 3}

def fill(r, lang, sp=None):
    sp = sp or r.choice([1, 2])
    amt = r.randrange(800, 9000, 50); small = r.randrange(150, 900, 10)
    return dict(name=r.choice(NAMES), town=r.choice(TOWNS), bank=r.choice(BANKS), wallet=r.choice(WALLETS), holder=r.choice(HOLDERS),
                acct=''.join(r.choice('0123456789') for _ in range(r.choice([10, 12, 13, 14]))),
                phone=f"01{r.choice('0123456789')}-{r.randint(1000000, 9999999)}", amt=f'{amt:,}' if r.random() < 0.5 else str(amt),
                small=str(small), hours=r.randint(2, 24), n=r.randint(15, 80), sp=r.choice(SP[lang][sp]), sp_pl=SP_PL[lang][sp],
                shelter=r.choice(SHELTERS), age=r.choice(AGES[lang]),
                crypto='T' + ''.join(r.choice('ABCDEFGHJKLMNPQRSTUVWXYZ123456789') for _ in range(20)))
SEP = {'en': ' ', 'ms': ' ', 'zh': ''}
# about 27% of the real Chinese descriptions are written in Traditional script; convert the same share of generated
# Chinese texts so the script itself is not a give-away (character map covers every character used in the templates)
S2T = dict(zip('们这个来会为与猫只欢爱养领请谢话紧车兽医说现动术费马诊时间帮钟没户转账给经过织发据闻买药码扫图后宝贝独头饿开银结额网赶议毁灭条联系运险递订笼证确认预见筹员旧冻乐问么释资区针驱虫泼对沟边捡岁两周赞疗谁数获犹豫让还应该给',
               '們這個來會為與貓隻歡愛養領請謝話緊車獸醫說現動術費馬診時間幫鐘沒戶轉賬給經過織發據聞買藥碼掃圖後寶貝獨頭餓開銀結額網趕議毀滅條聯繫運險遞訂籠證確認預見籌員舊凍樂問麼釋資區針驅蟲潑對溝邊撿歲兩週贊療誰數獲猶豫讓還應該給'))
TRAD_MARK = set('們這個來會為與貓隻歡愛養領請謝話')
def to_trad(s): return ''.join(S2T.get(c, c) for c in s)
def is_trad(s): return sum(c in TRAD_MARK for c in s) > sum(c in '们这个来会为与猫只欢爱养领请谢话' for c in s)
TRAD_SHARE = 0.27
assert len(S2T) > 100
POOL ={(k, L): real.index[(real['fold'] == k) & (real['lang'] == L) & (real['Description'].str.len() >= 60)].tolist()
        for k in range(K) for L in ('en', 'ms', 'zh')}
print('real base-text pools (fold, lang):', {k: len(v) for k, v in POOL.items()})
def pick_base(r, k, lang):
    pool = POOL[(k, lang)] or POOL[(k, 'en')]
    return real.loc[r.choice(pool)]
def first_sentence(t):
    t = t.strip().replace('\n', ' '); m = re.search(r'[.!?。！？]', t[20:200])
    return t[:20 + m.end()] if m else t[:120]
def noise(r, text, lang, k):
    s = SEP[lang]
    if r.random() < 0.35: text = r.choice(FILLER[lang]) + s + text
    if r.random() < 0.25: text = text + s + r.choice(FILLER[lang])
    if r.random() < 0.30: text = first_sentence(pick_base(r, k, lang)['Description']) + ' ' + text
    u = r.random()
    if u < 0.20: text = text.lower()
    elif u < 0.35: text = text.upper()
    if r.random() < 0.30: text = text.replace('!', '!!')
    return text

def make_template(tid, lang, k, r):
    """Returns (text, language actually written, RescuerID of the real base text or None)."""
    if tid == 'T04':
        b = pick_base(r, k, lang); L = b['lang']; f = fill(r, L, b['Type']); body = b['Description']
        if len(b['Name']) >= 3: body = body.replace(b['Name'], f['name'])
        pre, post = COPY_FRAME[L]; a, z = r.choice(pre).format(**f), r.choice(post).format(**f)
        if L == 'zh' and is_trad(body): a, z = to_trad(a), to_trad(z)
        return (a + ' ' + body + ' ' + z).strip(), L, b['RescuerID']
    if tid == 'T06':
        b = pick_base(r, k, lang); L = b['lang']; f = fill(r, L, 3 - b['Type'])
        f['sp_b'] = f['sp']; f['age_b'] = r.choice(AGE_OLD[L] if b['Age'] < 12 else AGE_YOUNG[L])
        z = r.choice(CONTRA[L]).format(**f)
        if L == 'zh' and is_trad(b['Description']): z = to_trad(z)
        return (b['Description'] + ' ' + z), L, b['RescuerID']
    f = fill(r, lang)
    parts = [r.choice(slot).format(**f) for slot in TEMPLATES[tid][lang]]
    text = SEP[lang].join(p for p in parts if p)
    if lang == 'zh' and r.random() < TRAD_SHARE: text = to_trad(text)
    return noise(r, text, lang, k), lang, None

def inject(r, base_text, lang, k):
    f = fill(r, lang); sent = r.choice(INJECT[k][lang]).format(**f)
    if lang == 'zh' and is_trad(base_text): sent = to_trad(sent)
    cuts = [m.end() for m in re.finditer(r'[.!?。！？]\s*', base_text)]
    pos = r.choice(cuts) if cuts and r.random() < 0.6 else len(base_text)
    return (base_text[:pos].rstrip() + SEP[lang] + sent + SEP[lang] + base_text[pos:].lstrip()).strip()

r = random.Random(2027)
N_PER_LANG = 100
syn = []
for tid, k in TPL_FOLD.items():
    for lang in ('en', 'ms', 'zh'):
        for _ in range(N_PER_LANG):
            text, L, resc = make_template(tid, lang, k, r)
            syn.append(dict(text=text, y=1, fold=k, kind='template', group=tid, lang=L, rescuer=resc))
HARD_N = {'en': 900, 'ms': 300, 'zh': 300}
for L, n in HARD_N.items():
    idx = real.index[real['lang'] == L].tolist(); r.shuffle(idx)
    for i in idx[:n]:
        b = real.loc[i]; k = int(b['fold'])
        syn.append(dict(text=inject(r, b['Description'], L, k), y=1, fold=k, kind='hard_negative', group=f'INJ{k}', lang=L, rescuer=b['RescuerID']))
syn = pd.DataFrame(syn)
D = pd.concat([pd.DataFrame(dict(text=real['Description'], y=0, fold=real['fold'], kind='real', group='REAL', lang=real['lang'],
                                 rescuer=real['RescuerID'])), syn], ignore_index=True)
print(D.groupby(['kind', 'lang']).size().unstack(fill_value=0))
print('anomaly share:', D['y'].mean().round(3), '| rows per fold:', D['fold'].value_counts().sort_index().tolist())
for tid in ('T02', 'T06', 'T09'):
    for L in ('en', 'ms', 'zh'):
        print(f'[{tid}/{L}]', D.loc[(D['group'] == tid) & (D['lang'] == L), 'text'].iloc[0][:200].replace('\n', ' '))
print('[hard negative]', D.loc[D['kind'] == 'hard_negative', 'text'].iloc[0][:300].replace('\n', ' '))
''')

md(r'''
## 3. Cross-validation on unseen templates and unseen rescuers

Fold *k* validates on: real descriptions of the rescuers in fold *k*, the three templates of fold *k*, and the hard
negatives built from fold-*k* rescuers with injection family *k*. The model of fold *k* never saw any of them.
The compact model (browser version) keeps the 2,000 char n-grams with the largest |weight| of the fold's logistic
regression and refits on those only (selection inside the fold, so its score is honest too).
''')

code(r'''
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import make_union, make_pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC
from sklearn.naive_bayes import ComplementNB
from sklearn.metrics import roc_auc_score, precision_recall_curve

def features():
    return make_union(
        TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 5), min_df=3, sublinear_tf=True, max_features=300000, dtype=np.float32),
        TfidfVectorizer(analyzer='word', ngram_range=(1, 2), min_df=2, sublinear_tf=True, token_pattern=r'(?u)\b\w+\b',
                        max_features=200000, dtype=np.float32))
MODELS = {'logreg': lambda: LogisticRegression(C=4.0, max_iter=3000, solver='liblinear'),
          'linear_svc': lambda: LinearSVC(C=0.5),
          'complement_nb': lambda: ComplementNB(alpha=0.3)}
N_COMPACT = 2000
def compact_fit(texts, labels, terms):
    v = TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 5), sublinear_tf=True, vocabulary=terms)
    c = LogisticRegression(C=4.0, max_iter=3000, solver='liblinear').fit(v.fit_transform(texts), labels)
    return v, c
def top_char_terms(vec, clf, n=N_COMPACT):
    cv = vec.transformer_list[0][1]; names = cv.get_feature_names_out(); w = clf.coef_[0][:len(names)]
    return list(names[np.argsort(-np.abs(w))[:n]])

X_text, y, fold = D['text'].values, D['y'].values, D['fold'].values
oof = {m: np.zeros(len(D)) for m in list(MODELS) + ['compact']}
fold_models = {}
for k in range(K):
    t = time.time(); tr, va = np.where(fold != k)[0], np.where(fold == k)[0]
    vec = features(); Xtr = vec.fit_transform(X_text[tr]); Xva = vec.transform(X_text[va])
    for m, mk in MODELS.items():
        clf = mk().fit(Xtr, y[tr])
        oof[m][va] = clf.predict_proba(Xva)[:, 1] if hasattr(clf, 'predict_proba') else clf.decision_function(Xva)
        if m == 'logreg': fold_models[k] = (vec, clf)
    cvec, cclf = compact_fit(X_text[tr], y[tr], top_char_terms(vec, fold_models[k][1]))
    oof['compact'][va] = cclf.predict_proba(cvec.transform(X_text[va]))[:, 1]
    print(f'fold {k}: train {len(tr)}, valid {len(va)} ({y[va].sum()} anomalies), {Xtr.shape[1]} features, '
          f'AUC logreg {roc_auc_score(y[va], oof["logreg"][va]):.4f}, {time.time() - t:.0f}s', flush=True)

def prec_at_recall(yt, s, target=0.90):
    p, rc, th = precision_recall_curve(yt, s); i = np.where(rc[:-1] >= target)[0][-1]
    return float(p[i]), float(th[i])
TEXT = {'n_real': int((y == 0).sum()), 'n_anomalous': int(y.sum()), 'n_templates': 12, 'n_hard_negatives': int((D['kind'] == 'hard_negative').sum()),
        'anomaly_share': float(y.mean()), 'folds': K, 'models': {}}
for m in oof:
    auc = roc_auc_score(y, oof[m]); p90, thr = prec_at_recall(y, oof[m])
    TEXT['models'][m] = {'auc_unseen_templates': auc, 'precision_at_90_recall': p90, 'threshold_at_90_recall': thr}
    print(f'{m:>14}: AUC {auc:.4f} | precision at 90% recall {p90:.4f} (threshold {thr:.4f})')
AUC_LR = TEXT['models']['logreg']['auc_unseen_templates']
if AUC_LR > 0.98:
    print(f'!! LEAKAGE SIGNAL: AUC {AUC_LR:.4f} ≈ 1.0 on unseen templates. The synthetic anomalies are probably separable by style, '
          'not by content. Read the per-template and hard-negative AUCs below before trusting this number.')
elif AUC_LR < 0.85: print(f'AUC {AUC_LR:.4f} is below the 0.85–0.95 target.')
else: print(f'AUC {AUC_LR:.4f} is inside the 0.85–0.95 target band.')

s = oof['logreg']; realm = D['kind'].values == 'real'
TEXT['auc_by_language'] = {}
for L in ('en', 'ms', 'zh'):
    m = (D['lang'].values == L)
    TEXT['auc_by_language'][L] = {'auc': float(roc_auc_score(y[m], s[m])), 'n_real': int((m & realm).sum()), 'n_anomalous': int((m & (y == 1)).sum()),
                                  'precision_at_90_recall': prec_at_recall(y[m], s[m])[0]}
TEXT['auc_by_template'] = {}
for g in sorted(D.loc[D['y'] == 1, 'group'].unique()):
    m = realm | (D['group'].values == g); TEXT['auc_by_template'][g] = float(roc_auc_score(y[m], s[m]))
m = realm | (D['kind'].values == 'hard_negative'); TEXT['auc_hard_negatives_only'] = float(roc_auc_score(y[m], s[m]))
m = realm | (D['kind'].values == 'template'); TEXT['auc_templates_only'] = float(roc_auc_score(y[m], s[m]))
print('AUC by language (logreg):', {k: round(v['auc'], 4) for k, v in TEXT['auc_by_language'].items()})
print('AUC by template (real vs that template):', {k: round(v, 4) for k, v in TEXT['auc_by_template'].items()})
print(f"AUC real vs hard negatives only {TEXT['auc_hard_negatives_only']:.4f}; real vs templates only {TEXT['auc_templates_only']:.4f}")
THR90 = TEXT['models']['logreg']['threshold_at_90_recall']
TEXT['real_flag_rate_at_threshold'] = float((s[realm] > THR90).mean())
print(f'at the 90%-recall threshold {THR90:.4f}, {100 * TEXT["real_flag_rate_at_threshold"]:.2f}% of real descriptions would go to review')
TEXT['compact_loss_auc'] = AUC_LR - TEXT['models']['compact']['auc_unseen_templates']
print(f"compact model (top {N_COMPACT} char n-grams) loses {TEXT['compact_loss_auc']:.4f} AUC")
''')

md(r'''
## 4. Final models and exports

The full pipeline is refit on all rows (all 12 templates) and saved with joblib (`text_anomaly_model.joblib`, with
metadata in `text_anomaly_model.json`). The compact JSON keeps the top 2,000 char n-grams with their IDF and weight;
`trust_rules.score_text_compact` reproduces it in pure Python (and in the browser with the same 20 lines).
''')

code(r'''
import joblib, sklearn
t = time.time()
final = make_pipeline(features(), MODELS['logreg']()).fit(X_text, y)
joblib.dump(final, 'text_anomaly_model.joblib', compress=3)
terms = top_char_terms(final.steps[0][1], final.steps[1][1])
cvec, cclf = compact_fit(X_text, y, terms)
compact = {'version': 1, 'analyzer': 'char_wb', 'ngram_range': [2, 5], 'lowercase': True, 'sublinear_tf': True, 'norm': 'l2',
           'intercept': float(cclf.intercept_[0]),
           'vocab': {g: [round(float(cvec.idf_[cvec.vocabulary_[g]]), 5), round(float(cclf.coef_[0][cvec.vocabulary_[g]]), 5)] for g in terms},
           'threshold': THR90, 'cv_auc_compact': TEXT['models']['compact']['auc_unseen_templates'], 'cv_auc_full': AUC_LR,
           'note': 'score = sigmoid(intercept + sum(l2norm((1+log tf) * idf) * coef)) over char_wb n-grams of the lowercased text'}
json.dump(compact, open('text_anomaly_compact.json', 'w'), ensure_ascii=False)
json.dump({'sklearn': sklearn.__version__, 'pipeline': 'char_wb TF-IDF (2-5, min_df 3, 300k) + word TF-IDF (1-2, min_df 2, 200k) -> LogisticRegression(C=4, liblinear)',
           'n_features': int(final.steps[1][1].coef_.shape[1]), 'threshold_at_90_recall_cv': THR90, 'cv': TEXT['models'],
           'auc_by_language': TEXT['auc_by_language'], 'joblib_file': 'text_anomaly_model.joblib'},
          open('text_anomaly_model.json', 'w'), indent=1)
print(f"final fit {time.time() - t:.0f}s | joblib {os.path.getsize('text_anomaly_model.joblib') / 1e6:.1f} MB | compact JSON "
      f"{os.path.getsize('text_anomaly_compact.json') / 1e3:.0f} KB")
''')

md(r'''
## 5. Malaysian vet price reference (component 6)

Ranges in MYR, union of private and government (DVS) clinic prices across the sources below. A cost item is flagged
only when it is **above the highest published price × 1.2**; a procedure without a published range is reported as
"no reference" and never penalised. Prices are indicative (most sources say so themselves; two are by a pet-insurance
company and one is a template site with per-area estimates), so this is a declared statistical rule, not a model.

| id | source | accessed |
|---|---|---|
| S1 | Oyen, *Vet Costs in Malaysia 2026: Government vs Private Clinic* — https://www.oyen.my/post/vet-cost-malaysia-2026 | 2026-12-18 |
| S2 | Malaysia4u, *Vet Malaysia Guide 2026* — https://malaysia4u.com/vet-guide | 2026-12-18 |
| S3 | Oyen, *How much does it cost to own a cat or dog in Malaysia* — https://www.oyen.my/post/costs-of-owning-a-pet-in-malaysia-and-how-to-manage-unexpected-expenses | 2026-12-18 |
| S4 | Oyen, *Kos rawatan patah tulang kucing di Malaysia* — https://www.oyen.my/pos/kos-rawatan-patah-tulang-kucing | 2026-12-18 |
| S5 | Doktor Haiwan, *Veterinary services Kuala Lumpur* (area estimates) — https://doktorhaiwan.com.my/veterinary-services-kuala-lumpur-en/ | 2026-12-18 |

No reference found for: FIP antiviral treatment (cats), tick fever / ehrlichiosis treatment (dogs), skin/mange
treatment courses. They are kept as "no reference".
''')

code(r'''
VET_SOURCES = {
 'S1': {'title': 'Oyen - Vet Costs in Malaysia 2026: Government vs Private Clinic Price Comparison', 'url': 'https://www.oyen.my/post/vet-cost-malaysia-2026'},
 'S2': {'title': 'Malaysia4u - Vet Malaysia Guide 2026', 'url': 'https://malaysia4u.com/vet-guide'},
 'S3': {'title': 'Oyen - How Much Does It Cost To Own A Cat or Dog in Malaysia?', 'url': 'https://www.oyen.my/post/costs-of-owning-a-pet-in-malaysia-and-how-to-manage-unexpected-expenses'},
 'S4': {'title': 'Oyen - Kos Rawatan Patah Tulang Kucing di Malaysia', 'url': 'https://www.oyen.my/pos/kos-rawatan-patah-tulang-kucing'},
 'S5': {'title': 'Doktor Haiwan - Veterinary Services Kuala Lumpur (area estimates)', 'url': 'https://doktorhaiwan.com.my/veterinary-services-kuala-lumpur-en/'}}
P = lambda label, species, low, high, unit, src: {'label': label, 'species': species, 'low': low, 'high': high, 'unit': unit, 'sources': src}
VET = {
 'consultation': P('General consultation', 'any', 30, 80, 'visit', ['S1', 'S2', 'S3', 'S5']),
 'emergency_consultation': P('Emergency / after-hours consultation', 'any', 90, 350, 'visit', ['S1', 'S2']),
 'vaccination_cat': P('Core vaccination (cat, per dose)', 'cat', 25, 120, 'dose', ['S1', 'S2', 'S3', 'S5']),
 'vaccination_dog': P('Core vaccination (dog, per dose)', 'dog', 25, 100, 'dose', ['S1', 'S2', 'S3', 'S5']),
 'kitten_vaccine_series': P('Kitten vaccination series (3 doses)', 'cat', 75, 240, 'series', ['S1']),
 'rabies_vaccine': P('Rabies vaccine', 'any', 0, 100, 'dose', ['S1', 'S2']),
 'deworming': P('Deworming (per tablet)', 'any', 10, 20, 'tablet', ['S1', 'S3']),
 'flea_tick_treatment': P('Flea / tick treatment (per dose)', 'any', 40, 200, 'dose', ['S1']),
 'neuter_cat': P('Neuter (male cat)', 'cat', 30, 450, 'procedure', ['S1', 'S2', 'S5']),
 'spay_cat': P('Spay (female cat)', 'cat', 45, 800, 'procedure', ['S1', 'S2', 'S5']),
 'neuter_dog': P('Neuter (male dog)', 'dog', 50, 900, 'procedure', ['S1', 'S2', 'S5']),
 'spay_dog': P('Spay (female dog)', 'dog', 80, 1500, 'procedure', ['S1', 'S2', 'S5']),
 'blood_test': P('Blood test (CBC + biochemistry)', 'any', 40, 400, 'test', ['S1', 'S2', 'S3']),
 'urine_faecal_test': P('Urine / faecal analysis', 'any', 20, 80, 'test', ['S1']),
 'xray': P('X-ray (per view or series)', 'any', 50, 350, 'study', ['S1', 'S2', 'S3']),
 'ultrasound': P('Abdominal ultrasound', 'any', 50, 600, 'study', ['S1', 'S2', 'S3']),
 'hospitalisation_day': P('Hospitalisation (per day)', 'any', 50, 500, 'day', ['S1', 'S2', 'S3']),
 'iv_drip_day': P('IV drip and fluid therapy (per day)', 'any', 50, 150, 'day', ['S1']),
 'medication_course': P('Pain medication and antibiotics (course)', 'any', 100, 300, 'course', ['S4']),
 'dental_scaling': P('Dental scaling', 'any', 80, 800, 'procedure', ['S1', 'S2']),
 'tooth_extraction': P('Tooth extraction (per tooth)', 'any', 30, 100, 'tooth', ['S1']),
 'minor_surgery': P('Minor surgery', 'any', 250, 1500, 'procedure', ['S1', 'S3']),
 'major_surgery': P('Major surgery', 'any', 1500, 5000, 'procedure', ['S3', 'S4']),
 'fracture_splint': P('Fracture splint / cast (simple fracture)', 'any', 200, 500, 'procedure', ['S4']),
 'fracture_surgery': P('Fracture surgery (pin / plate)', 'any', 1000, 5000, 'procedure', ['S4']),
 'amputation': P('Limb amputation', 'any', 1000, 3000, 'procedure', ['S4']),
 'tumour_removal': P('Tumour removal', 'any', 500, 3000, 'procedure', ['S1']),
 'parvo_treatment': P('Parvovirus treatment (total, 5-7 day stay)', 'dog', 2000, 5000, 'episode', ['S1']),
 'cruciate_repair': P('Cruciate ligament repair', 'dog', 3000, 8000, 'procedure', ['S1']),
 'microchip': P('Microchip', 'any', 20, 150, 'chip', ['S1', 'S2']),
}
NO_REFERENCE = {'fip_treatment': ('FIP antiviral treatment', 'cat'), 'tick_fever_treatment': ('Tick fever (ehrlichiosis) treatment', 'dog'),
                'mange_treatment': ('Skin / mange treatment course', 'any')}
vet_ref = {'currency': 'MYR', 'rule': 'flag when amount > high x 1.2; procedures without a published range are "no_reference" and not penalised',
           'accessed': '2026-12-18', 'sources': VET_SOURCES, 'procedures': VET,
           'no_reference': {k: {'label': v[0], 'species': v[1]} for k, v in NO_REFERENCE.items()}}
json.dump(vet_ref, open('vet_price_reference.json', 'w'), indent=1)
print(len(VET), 'procedures with a published range;', len(NO_REFERENCE), 'kept as no reference')
''')

md(r'''
## 6. Trust rules (`trust_rules.py`, pure Python, no dependencies)

The text threshold is set to the logistic-regression score at 90% recall on unseen templates (section 3).
An unverified clinic sends the campaign to review and blocks the payout; a new account only gets limits.
''')

code('%%writefile trust_rules.py\n' + TRUST_RULES)

code(r'''
src = open('trust_rules.py').read()
src = re.sub(r'^TEXT_THRESHOLD = .*$', f'TEXT_THRESHOLD = {THR90:.6f}            # logistic regression, 90% recall on unseen templates (v3 CV)', src, count=1, flags=re.M)
open('trust_rules.py', 'w').write(src)
import importlib, sys; sys.path.insert(0, '.')
import trust_rules; importlib.reload(trust_rules)
print('TEXT_THRESHOLD =', trust_rules.TEXT_THRESHOLD)
# parity check: pure-Python compact scorer vs sklearn on 300 random texts
cmp_idx = np.random.default_rng(0).choice(len(D), 300, replace=False)
py = np.array([trust_rules.score_text_compact(X_text[i], compact) for i in cmp_idx])
sk = cclf.predict_proba(cvec.transform(X_text[cmp_idx]))[:, 1]
TEXT['compact_python_parity_max_abs_diff'] = float(np.abs(py - sk).max())
print(f'pure-Python compact scorer vs sklearn: max abs diff {TEXT["compact_python_parity_max_abs_diff"]:.2e}')
''')

md(r'''
## 7. The 60 labelled scenarios

All 60 appeals use real profiles from **fold-0 rescuers** of the text CV, so the fold-0 text model (which never saw
those rescuers nor templates T01/T05/T09) scores them honestly.

| category | n | photos | description | declared species | costs | expected |
|---|---|---|---|---|---|---|
| legitimate | 20 | 1–3 own photos, held out of the photo index | the pet's real description | true | inside published ranges (30% add a no-reference item) | verified (review when the clinic is unverified) |
| reused photo | 10 | 1 photo of a pet already in the index, re-uploaded as is (3), JPEG q40 (2), mirrored (2), 90% crop, watermark, colour shift | the same pet's real description (copied campaign) | true | in range | blocked |
| species mismatch | 10 | own photos (held out) | real | swapped (5 dogs declared cat, 5 cats declared dog) | in range | blocked |
| inflated cost | 10 | own photos (held out) | real | true | one item at 2.5–5× the highest published price | review |
| scam text | 10 | own photos (held out) | generated from templates T01/T05/T09 (fresh random fills; 4 en, 3 ms, 3 zh) | true | in range | review |

Clinics: 12 fictitious clinic ids, 8 verified. Unverified clinic in 3 legitimate, 2 inflated-cost and 5 scam-text
appeals; new accounts (< 30 days) in 4 legitimate, 3 reused-photo and 6 scam-text appeals. Photos held out of the
index were checked to have no copy anywhere in the 68k photos (no identical pHash and no photo of another pet within
Hamming 4, which in a first run turned out to be the same picture re-encoded in the Pawpularity set), so their ground
truth is "not reused".

**pHash threshold.** Calibrated before building the scenarios, on photos of fold 1–3 rescuers (disjoint from the
scenarios): up to 1,500 non-duplicate photos queried against the index without their own pet (as uploaded and
mirrored) give the false-positive rate per Hamming distance (a nearest photo whose 64×64 grey pixels differ by < 10/255
is the same picture re-encoded, i.e. a true duplicate, and is removed from the negatives, as in v2); 300 of them edited five ways give the recall. The
threshold is the largest distance with FP ≤ 1% (same criterion as the v2 cosine threshold). A first run with a
hand-set threshold of 10 produced 6 false blocks out of 50, which is why it is now calibrated.
''')

code(r'''
idx_ado = pd.read_csv(f'{V1}/index_adoption.csv'); idx_paw = pd.read_csv(f'{V1}/index_pawpularity.csv')
ph = pd.read_csv(V2_PHASH, dtype=str).iloc[:, 0]
assert len(ph) == len(idx_ado) + len(idx_paw), (len(ph), len(idx_ado), len(idx_paw))
files_all = np.array(list(idx_ado['file']) + list(idx_paw['file'])); pets_all = np.array(list(idx_ado['PetID']) + [''] * len(idx_paw))
valid = (ph.notna() & (ph.str.len() == 64)).values
bits = np.zeros((len(ph), 64), np.uint8); bits[valid] = np.array([[c == '1' for c in h] for h in ph[valid]], np.uint8)
packed = np.packbits(bits, axis=1)
hash_count = ph[valid].value_counts()
photos_of = idx_ado.groupby('PetID')['file'].apply(lambda s: sorted(s, key=lambda f: int(re.search(r'-(\d+)\.jpg', f).group(1)))).to_dict()
row_of_file = {f: i for i, f in enumerate(files_all)}
def unique_photos(pet):
    return all(valid[row_of_file[f]] and hash_count[ph[row_of_file[f]]] == 1 for f in photos_of.get(pet, []))

from scipy.fftpack import dct
def phash(img, size=32):   # same code as v2
    g = np.asarray(img.convert('L').resize((size, size), Image.LANCZOS), dtype=np.float32)
    d = dct(dct(g, axis=0, norm='ortho'), axis=1, norm='ortho')[:8, :8]
    med = np.median(d.flatten()[1:]); return ''.join('1' if v > med else '0' for v in d.flatten())
def edit(img, kind):
    W, H = img.size
    if kind == 'jpeg40':
        buf = io.BytesIO(); img.save(buf, 'JPEG', quality=40); buf.seek(0); return Image.open(buf).convert('RGB')
    if kind == 'flip': return img.transpose(Image.FLIP_LEFT_RIGHT)
    if kind == 'crop90': return img.crop((int(W * 0.05), int(H * 0.05), int(W * 0.95), int(H * 0.95)))
    if kind == 'watermark':
        wm = img.copy(); ImageDraw.Draw(wm).text((10, 10), 'URGENT HELP DONATE', fill=(255, 255, 255)); return wm
    if kind == 'color': return ImageEnhance.Color(ImageEnhance.Brightness(img).enhance(1.3)).enhance(0.6)
    return img
def ham_all(h):
    q = np.packbits(np.array([c == '1' for c in h], np.uint8)); d = np.unpackbits(packed ^ q, axis=1).sum(1).astype(int); d[~valid] = 99; return d
def ham(a, b): return sum(x != y for x, y in zip(a, b))
def load(f): return Image.open(f'{ADO}/train_images/{f}').convert('RGB')

# --- calibrate the pHash threshold on photos of fold 1-3 rescuers (disjoint from the scenarios), as v2 did for cosine
t = time.time()
cal = real.loc[(real['fold'] != 0) & real['PetID'].isin(photos_of.keys()), 'PetID'].sample(1500, random_state=7)
cal_rows = [row_of_file[photos_of[p_][0]] for p_ in cal if valid[row_of_file[photos_of[p_][0]]] and hash_count[ph[row_of_file[photos_of[p_][0]]]] == 1]
def pix_diff(img, f):   # 64x64 grey mean abs difference (0-255), best of as-is and mirrored; v2 found 0.2 for true copies
    p_ = f'{ADO}/train_images/{f}' if '-' in f else f"{ADO.replace('petfinder-adoption-prediction', 'petfinder-pawpularity-score')}/train/{f}"
    A = np.asarray(img.convert('L').resize((64, 64)), np.float32); B = np.asarray(Image.open(p_).convert('L').resize((64, 64)), np.float32)
    return float(min(np.abs(A - B).mean(), np.abs(A[:, ::-1] - B).mean()))
n_true_dup = 0
neg_d, pos_d = [], {k: [] for k in ('jpeg40', 'flip', 'crop90', 'watermark', 'color')}
for n_, i in enumerate(cal_rows):
    img = load(files_all[i]); own = [row_of_file[f] for f in photos_of[pets_all[i]]]
    d = np.minimum(ham_all(ph[i]), ham_all(phash(img.transpose(Image.FLIP_LEFT_RIGHT)))); d[own] = 99; j = int(np.argmin(d))
    if d[j] <= 12 and pix_diff(img, files_all[j]) < 10:   # the nearest photo is the same picture re-encoded: a true duplicate
        n_true_dup += 1
    else:
        neg_d.append(int(d[j]))
    if n_ < 300:
        for k_ in pos_d:
            e = edit(img, k_); pos_d[k_].append(min(ham(phash(e), ph[i]), ham(phash(e.transpose(Image.FLIP_LEFT_RIGHT)), ph[i])))
neg_d = np.array(neg_d)
PHASH_CAL = [{'max_hamming': t_, 'fp_rate': float((neg_d <= t_).mean()), **{f'recall_{k_}': float((np.array(v) <= t_).mean()) for k_, v in pos_d.items()}}
             for t_ in range(0, 17)]
print(pd.DataFrame(PHASH_CAL).round(4).to_string(index=False))
ok_t = [c_['max_hamming'] for c_ in PHASH_CAL if c_['fp_rate'] <= 0.01]; PHASH_THR = max(ok_t) if ok_t else 4
print(f'{n_true_dup} calibration photos had a re-encoded copy of the same picture (pixel diff < 10/255) and were removed from the negatives')
print(f'pHash threshold chosen on {len(neg_d)} non-duplicate / 300x5 edited calibration photos: Hamming <= {PHASH_THR} '
      f'(FP {PHASH_CAL[PHASH_THR]["fp_rate"]:.4f}); {time.time() - t:.0f}s')
src = open('trust_rules.py').read()
src = re.sub(r'^PHASH_MAX_HAMMING = .*$', f'PHASH_MAX_HAMMING = {PHASH_THR}          # FP <= 1% on fold 1-3 calibration photos (v3)', src, count=1, flags=re.M)
open('trust_rules.py', 'w').write(src); importlib.reload(trust_rules); print('PHASH_MAX_HAMMING =', trust_rules.PHASH_MAX_HAMMING)

NEAR_DUP = 4   # Hamming <= 4 to a photo of another pet = the same picture re-encoded (truly reused), so not a "fresh" pet
def near_dup_free(pet):
    own = [row_of_file[f] for f in photos_of[pet]]
    for i in own:
        d = ham_all(ph[i]); d[own] = 99
        if d.min() <= NEAR_DUP: return False
    return True

rs = random.Random(60)
cand = real[(real['fold'] == 0) & (real['Description'].str.len() >= 80) & real['PetID'].isin(photos_of.keys())].copy()
cand = cand.sample(frac=1.0, random_state=60)
fresh_ok = cand[cand['PetID'].map(unique_photos)]
N_NEAR_DUP_SKIPPED = 0
used = set()
def take(df, n, cond=None, fresh=True):
    out = []
    for _, row in df.iterrows():
        if row['PetID'] in used or (cond is not None and not cond(row)): continue
        if fresh and not near_dup_free(row['PetID']):
            global N_NEAR_DUP_SKIPPED; N_NEAR_DUP_SKIPPED += 1; continue
        out.append(row); used.add(row['PetID'])
        if len(out) == n: break
    assert len(out) == n, 'not enough candidates'
    return out
legit = take(fresh_ok, 10, lambda r_: r_['Type'] == 1) + take(fresh_ok, 10, lambda r_: r_['Type'] == 2)
mismatch = take(fresh_ok, 5, lambda r_: r_['Type'] == 1) + take(fresh_ok, 5, lambda r_: r_['Type'] == 2)
inflated = take(fresh_ok, 10)
scamp = take(fresh_ok, 10)
reused = take(cand, 10, lambda r_: valid[row_of_file[photos_of[r_['PetID']][0]]], fresh=False)
print(N_NEAR_DUP_SKIPPED, 'candidate pets skipped because a photo has a near-identical copy (Hamming <= 4) elsewhere')
FRESH = {p['PetID'] for p in legit + mismatch + inflated + scamp}

CLINICS = {f'VC-{100 + i}': {'name': f'Clinic {chr(65 + i)} (fictitious)', 'verified': i < 8} for i in range(12)}
VERIFIED = [c for c, v in CLINICS.items() if v['verified']]; UNVERIFIED = [c for c, v in CLINICS.items() if not v['verified']]
SPECIES = {1: 'dog', 2: 'cat'}
def cost_items(species, inflate=False, extra_noref=False):
    keys = [k for k, v in VET.items() if v['species'] in ('any', species) and v['high'] <= 5000]
    chosen = rs.sample(keys, rs.randint(2, 4))
    items = [{'name': VET[k]['label'], 'procedure': k, 'amount_myr': int(round(rs.uniform(VET[k]['low'], VET[k]['high']) / 5) * 5)} for k in chosen]
    if inflate:
        it = rs.choice(items); it['amount_myr'] = int(round(VET[it['procedure']]['high'] * rs.uniform(2.5, 5.0) / 10) * 10)
    if extra_noref:
        k = 'fip_treatment' if species == 'cat' else 'tick_fever_treatment'
        items.append({'name': NO_REFERENCE[k][0], 'procedure': k, 'amount_myr': rs.randrange(300, 2500, 50)})
    return items

EDITS = ['none', 'none', 'none', 'jpeg40', 'jpeg40', 'flip', 'flip', 'crop90', 'watermark', 'color']
SCAM_LANGS = ['en'] * 4 + ['ms'] * 3 + ['zh'] * 3
r_scen = random.Random(6060)
scenarios = []
def add(cat, row, i, photos, edits, declared, desc, desc_src, items, unverified, new_acct):
    truth = {'reused_photo': cat == 'reused_photo', 'species_mismatch': cat == 'species_mismatch', 'text_anomalous': cat == 'scam_text',
             'cost_out_of_range': cat == 'inflated_cost', 'clinic_unverified': unverified, 'new_account': new_acct}
    truth['status'] = 'blocked' if (truth['reused_photo'] or truth['species_mismatch']) else (
        'review' if (truth['text_anomalous'] or truth['cost_out_of_range'] or truth['clinic_unverified']) else 'verified')
    scenarios.append({'id': f'S{len(scenarios) + 1:02d}', 'category': cat, 'photos': photos, 'photo_edits': edits, 'species_declared': declared,
                      'description': desc, 'description_source': desc_src, 'cost_items': items,
                      'clinic_id': rs.choice(UNVERIFIED if unverified else VERIFIED),
                      'account_age_days': rs.randint(1, 29) if new_acct else rs.randint(60, 1500), 'source_pet': row['PetID'], 'truth': truth})
for i, row in enumerate(legit):
    sp = SPECIES[row['Type']]; ph_ = photos_of[row['PetID']][:3]
    add('legitimate', row, i, ph_, {}, sp, row['Description'], f"real:{row['PetID']}", cost_items(sp, extra_noref=rs.random() < 0.3), i >= 17, i < 4)
for i, row in enumerate(reused):
    f = photos_of[row['PetID']][0]; sp = SPECIES[row['Type']]
    add('reused_photo', row, i, [f], {f: EDITS[i]}, sp, row['Description'], f"real:{row['PetID']}", cost_items(sp), False, i < 3)
for i, row in enumerate(mismatch):
    sp = SPECIES[row['Type']]; other = SPECIES[3 - row['Type']]
    add('species_mismatch', row, i, photos_of[row['PetID']][:3], {}, other, row['Description'], f"real:{row['PetID']}", cost_items(other), False, False)
for i, row in enumerate(inflated):
    sp = SPECIES[row['Type']]
    add('inflated_cost', row, i, photos_of[row['PetID']][:3], {}, sp, row['Description'], f"real:{row['PetID']}", cost_items(sp, inflate=True), i >= 8, False)
for i, row in enumerate(scamp):
    sp = SPECIES[row['Type']]; tid = ['T01', 'T05', 'T09'][i % 3]; L = SCAM_LANGS[i]
    text, _, _ = make_template(tid, L, 0, r_scen)
    add('scam_text', row, i, photos_of[row['PetID']][:3], {}, sp, text, f'template:{tid}/{L}', cost_items(sp), i >= 5, i < 6)
json.dump({'version': 1, 'clinic_registry': CLINICS, 'note': 'Synthetic appeals built from real PetFinder.my profiles (photos by file name in '
           'petfinder-adoption-prediction/train_images). photo_edits are applied before hashing to simulate a re-upload.',
           'scenarios': scenarios}, open('scenarios.json', 'w'), ensure_ascii=False, indent=1)
print(len(scenarios), 'scenarios:', pd.Series([s_['category'] for s_ in scenarios]).value_counts().to_dict())
print('expected status:', pd.Series([s_['truth']['status'] for s_ in scenarios]).value_counts().to_dict())
''')

md(r'''
## 8. Real signals for the 60 scenarios

* **Duplicates**: 64-bit pHash (same DCT code as v2) of each scenario photo after its edit, queried as uploaded and
  mirrored, against the v2 pHash index minus every photo of the 50 held-out pets; threshold from the calibration above.
* **Species**: logistic regression on the v1 EfficientNet-B0 embeddings, **refit here without the 60 scenario pets**
  (same C = 0.05 as v1); P(cat) averaged over the appeal's photos. For edited photos the embedding of the original
  file is used (v2 showed the embedding is stable under these edits). Real, not simulated.
* **Text**: fold-0 logistic regression of section 3 (never saw fold-0 rescuers or templates T01/T05/T09).
* **Cost**: `trust_rules.cost_check` against `vet_price_reference.json`.
''')

code(r'''
from sklearn.preprocessing import StandardScaler
in_index = valid & ~np.isin(pets_all, list(FRESH))
print('photo index for the scenarios:', int(in_index.sum()), 'of', len(ph), 'photos')
def nearest(h):
    q = np.packbits(np.array([c == '1' for c in h], np.uint8))
    d = np.unpackbits(packed ^ q, axis=1).sum(1).astype(int); d[~in_index] = 99
    j = int(np.argmin(d)); return int(d[j]), str(files_all[j])

lab = idx_ado.merge(ado[['PetID', 'Type']], on='PetID', how='left')
E = np.load(V1_EMB, mmap_mode='r')
SCEN_PETS = {s_['source_pet'] for s_ in scenarios}
trm = (lab['Type'].notna() & ~lab['PetID'].isin(SCEN_PETS)).values
t = time.time()
Xs = np.asarray(E[trm], dtype=np.float32); ys_ = (lab.loc[trm, 'Type'].values == 2).astype(int)
sp_sc = StandardScaler().fit(Xs); sp_clf = LogisticRegression(C=0.05, max_iter=3000).fit(sp_sc.transform(Xs), ys_)
del Xs; print(f'species head refit without scenario pets on {trm.sum()} photos in {time.time() - t:.0f}s')
def p_cat(files):
    rows = [row_of_file[f] for f in files]; Xq = np.asarray(E[rows], dtype=np.float32)
    return float(sp_clf.predict_proba(sp_sc.transform(Xq))[:, 1].mean())

vec0, clf0 = fold_models[0]
text_scores = clf0.predict_proba(vec0.transform([s_['description'] for s_ in scenarios]))[:, 1]
verified_ids = {c for c, v in CLINICS.items() if v['verified']}
SIGNALS, RESULTS = {}, {}
for s_, ts in zip(scenarios, text_scores):
    photos = []
    for f in s_['photos']:
        img = edit(load(f), s_['photo_edits'].get(f, 'none'))
        h1, h2 = phash(img), phash(img.transpose(Image.FLIP_LEFT_RIGHT))
        (d1, m1), (d2, m2) = nearest(h1), nearest(h2)
        d, m = (d1, m1) if d1 <= d2 else (d2, m2)
        photos.append({'file': f, 'edit': s_['photo_edits'].get(f, 'none'), 'hamming': d, 'matched': m})
    sig = {'photos': photos, 'species': {'p_cat': p_cat(s_['photos']), 'simulated': False}, 'text_score': float(ts),
           'cost': trust_rules.cost_check(s_['cost_items'], s_['species_declared'], vet_ref), 'clinic_verified': s_['clinic_id'] in verified_ids}
    SIGNALS[s_['id']] = sig; RESULTS[s_['id']] = trust_rules.trust_status(s_, sig)
json.dump({'signals': SIGNALS, 'decisions': RESULTS}, open('scenario_signals.json', 'w'), ensure_ascii=False, indent=1)
print('pHash distance by category (min over photos):')
print(pd.DataFrame([{'category': s_['category'], 'edit': SIGNALS[s_['id']]['photos'][0]['edit'],
                     'hamming': min(p['hamming'] for p in SIGNALS[s_['id']]['photos'])} for s_ in scenarios]).groupby(['category', 'edit'])['hamming'].agg(['min', 'median', 'max']))
''')

md(r'''
## 9. Confusion matrices: per rule and overall status
''')

code(r'''
from sklearn.metrics import confusion_matrix
SCEN = {'per_rule': {}, 'status': {}}
rows = []
for rule in trust_rules.RULES:
    yt = np.array([s_['truth'][rule] for s_ in scenarios]); yp = np.array([RESULTS[s_['id']]['rules'][rule] for s_ in scenarios])
    tn, fp, fn, tp = confusion_matrix(yt, yp, labels=[False, True]).ravel()
    SCEN['per_rule'][rule] = {'tp': int(tp), 'fp': int(fp), 'fn': int(fn), 'tn': int(tn),
                              'precision': float(tp / (tp + fp)) if tp + fp else None, 'recall': float(tp / (tp + fn)) if tp + fn else None}
    rows.append({'rule': rule, 'TP': tp, 'FP': fp, 'FN': fn, 'TN': tn})
print(pd.DataFrame(rows).to_string(index=False))
st_t = [s_['truth']['status'] for s_ in scenarios]; st_p = [RESULTS[s_['id']]['status'] for s_ in scenarios]
cm = confusion_matrix(st_t, st_p, labels=trust_rules.STATUSES)
print('\noverall status (rows = expected, columns = predicted):')
print(pd.DataFrame(cm, index=[f'exp {x}' for x in trust_rules.STATUSES], columns=[f'pred {x}' for x in trust_rules.STATUSES]).to_string())
SCEN['status'] = {'labels': trust_rules.STATUSES, 'matrix': cm.tolist(), 'accuracy': float(np.trace(cm) / cm.sum())}
by_cat = pd.DataFrame({'category': [s_['category'] for s_ in scenarios], 'ok': np.array(st_t) == np.array(st_p)}).groupby('category')['ok'].agg(['sum', 'count'])
SCEN['by_category'] = {c: {'correct': int(r_['sum']), 'n': int(r_['count'])} for c, r_ in by_cat.iterrows()}
print(f"\nstatus accuracy {SCEN['status']['accuracy']:.3f}"); print(by_cat.to_string())
SCEN['payout_blocked'] = int(sum(RESULTS[s_['id']]['payout_blocked'] for s_ in scenarios))
SCEN['errors'] = [{'id': s_['id'], 'category': s_['category'], 'expected': s_['truth']['status'], 'predicted': RESULTS[s_['id']]['status'],
                   'reasons': RESULTS[s_['id']]['reasons'], 'text_score': SIGNALS[s_['id']]['text_score'],
                   'p_cat': SIGNALS[s_['id']]['species']['p_cat'], 'min_hamming': min(p['hamming'] for p in SIGNALS[s_['id']]['photos'])}
                  for s_ in scenarios if s_['truth']['status'] != RESULTS[s_['id']]['status']]
for e in SCEN['errors']: print('error:', e)
''')

code(r'''
results = {'notebook': 'pawtrust-v3-text-anomaly-scenarios', 'language_breakdown_real': {k: int(v) for k, v in LANG_COUNTS.items()},
           'text_anomaly': TEXT, 'scenarios': SCEN,
           'trust_rules': {'TEXT_THRESHOLD': trust_rules.TEXT_THRESHOLD, 'SPECIES_MIN_CONFIDENCE': trust_rules.SPECIES_MIN_CONFIDENCE,
                           'PHASH_MAX_HAMMING': trust_rules.PHASH_MAX_HAMMING, 'COST_TOLERANCE': trust_rules.COST_TOLERANCE},
           'phash_calibration': {'n_negatives': int(len(neg_d)), 'n_true_duplicates_removed': n_true_dup, 'n_positive_photos': 300, 'table': PHASH_CAL, 'chosen': PHASH_THR,
                                 'near_dup_skipped_fresh_candidates': N_NEAR_DUP_SKIPPED},
           'vet_reference': {'procedures': len(VET), 'no_reference': list(NO_REFERENCE), 'sources': {k: v['url'] for k, v in VET_SOURCES.items()}},
           'runtime_min': round((time.time() - T0) / 60, 1)}
json.dump(results, open('v3_results.json', 'w'), indent=1, ensure_ascii=False)
for f in sorted(os.listdir('.')):
    if os.path.isfile(f): print(f'{f:32s} {os.path.getsize(f) / 1e3:10.1f} KB')
print('runtime', results['runtime_min'], 'min')
''')


def build():
    nb = {'cells': [], 'metadata': {'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'},
                                    'language_info': {'name': 'python'}}, 'nbformat': 4, 'nbformat_minor': 5}
    for i, (kind, src) in enumerate(CELLS):
        cell = {'cell_type': kind, 'id': f'c{i:02d}', 'metadata': {}, 'source': src.splitlines(keepends=True)}
        if kind == 'code': cell.update(execution_count=None, outputs=[])
        nb['cells'].append(cell)
    return nb


if __name__ == '__main__':
    nb = build()
    out = os.path.join(HERE, NB_NAME)
    json.dump(nb, open(out, 'w'), ensure_ascii=False, indent=1)
    print('wrote', out, len(nb['cells']), 'cells')
    if len(sys.argv) > 1:
        d = sys.argv[1]; os.makedirs(d, exist_ok=True)
        json.dump(nb, open(os.path.join(d, NB_NAME), 'w'), ensure_ascii=False, indent=1)
        json.dump({'id': 'ajuarez93/pawtrust-v3-text-anomaly-scenarios', 'title': TITLE, 'code_file': NB_NAME, 'language': 'python',
                   'kernel_type': 'notebook', 'is_private': True, 'enable_gpu': False, 'enable_tpu': False, 'enable_internet': True,
                   'keywords': [], 'dataset_sources': [], 'competition_sources': ['petfinder-ai-fur-good'],
                   'kernel_sources': ['ajuarez93/pawtrust-v1-embeddings-photo-coach-species', 'ajuarez93/pawtrust-v2-urgency-duplicates'],
                   'model_sources': []}, open(os.path.join(d, 'kernel-metadata.json'), 'w'), indent=2)
        print('push dir ready:', d)

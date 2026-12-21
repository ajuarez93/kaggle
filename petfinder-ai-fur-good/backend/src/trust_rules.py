"""PawTrust trust status: explicit, hand-weighted rules (not a trained score).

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

TEXT_THRESHOLD = 0.099721            # logistic regression, 90% recall on unseen templates (v3 CV)
SPECIES_MIN_CONFIDENCE = 0.80
PHASH_MAX_HAMMING = 9          # FP <= 1% on fold 1-3 calibration photos (v3)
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

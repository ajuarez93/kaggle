# Workflow

How a notebook goes from an idea to a Kaggle submission and a commit in this repo.

## Steps

1. **Author locally.** Write the notebook as an `.ipynb` file in the competition folder, named `v<N>-<description>.ipynb`. Each competition keeps one file per version.
2. **Import into Kaggle.** In Kaggle, use *File > Import Notebook* and upload the file. Kaggle's Monaco editor does not accept injected code, so importing is the reliable way to get a full notebook into the editor.
3. **Run.** Run all cells on Kaggle Notebooks (CPU). Check the printed local metric (OOF AUC or balanced accuracy).
4. **Save.** Use *Save Version* so the notebook is versioned. For a code competition, turn internet off in the session before you save the version you submit (see [Lessons](#lessons)).
5. **Submit.** Submit from the editor or the saved version. Kaggle re-runs the notebook for the submission, so wait for that run to finish. Note the public score.
6. **Publish.** Make the notebook public when it is ready (Apache 2.0).
7. **Log and commit.** Add one line to the results table in the competition README (version, what changed, local metric, public score, date). Commit the notebook and the README together.

## Data path gotcha

Inside Kaggle the competition files are under:

```
/kaggle/input/competitions/<slug>/
```

For example `/kaggle/input/competitions/playground-series-s6e12/train.csv`. This differs from the older `/kaggle/input/<slug>/` form that many public notebooks use. Notebooks here set one path variable at the top (`P = '/kaggle/input/competitions/<slug>/'`) and build every file path from it.

## Validation rules

The local metric must predict the public leaderboard, so the split must match how the test set was built.

- **Tabular, i.i.d. rows (Playground S6E12):** `StratifiedKFold(n_splits=5, shuffle=True, random_state=42)`. Stratifying keeps the positive rate (17.8%) equal in every fold. The metric is out-of-fold (OOF) ROC AUC over all train rows. Test predictions are the mean over the fold models. Reuse the same fold indices when comparing or blending models.
- **Novartis (survival):** `StratifiedKFold(5)` on the event indicator `PROGRESS`, so each fold keeps the event rate (52.9%). The metric is Harrell's C-index. Train has only registry patients (`STUDYTYPE=2`); the hidden test also has trial patients, so the local score is not a full copy of the public metric. From v3 a trial-like slice of the registry (first ECOG 0-1, dominant regimen, follow-up censored at 38 months) is scored too.
- **Name That LLM:** `GroupKFold(n_splits=5)` with `groups=prompt_id`. The hidden test passages answer prompts that are not in train. A random split would put passages of the same prompt in both train and validation. The model would then learn prompt topic words and the local score would be too high. Grouping by prompt removes that leak and mimics the real test setup.

## Result logging

- One line per version in the results table of the competition README.
- Columns: version, what changed, local metric, public LB, date.
- A value that is not known yet is written as `pending`. Nothing is estimated.
- Local metric and public score are both kept, so a gap between them is visible.

## Lessons

1. **Check the data path first.** Competition files are under `/kaggle/input/competitions/<slug>/`, not `/kaggle/input/<slug>/`. A wrong path fails on the first cell.
2. **Quick Save does not keep output files for submission.** Submitting from the editor re-runs the notebook, so a 50-minute notebook means a 50-minute wait before the score appears.
3. **LinearSVC does not scale here.** About 500k rows by 700k sparse features took more than 30 minutes per fold in a Kaggle CPU session. Use `SGDClassifier` instead.
4. **Code competitions need internet off.** Disable internet in the session before you save the version you submit. Datasets and models must be attached as inputs.
5. **Kaggle CPU sessions have 19.5 GB RAM.** For about 500k documents, either subsample or hash with small n-gram ranges. A vocabulary `TfidfVectorizer` and a full-pool `HashingVectorizer` with wide ranges both ran out of memory in Name That LLM v3.
6. **`lifelines` is not in the Kaggle image.** With internet off it cannot be installed. Novartis v1 uses XGBoost `survival:cox` and its own C-index function. To use lifelines, ship it as an attached dataset.
7. **XGBoost rejects some feature names.** Names that contain `[`, `]` or `<` raise an error. Sanitise column names (replace those characters) before building the `DMatrix`.

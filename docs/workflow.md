# Workflow

How a notebook goes from an idea to a Kaggle submission and a commit in this repo.

## Steps

1. **Author locally.** Write the notebook as an `.ipynb` file in the competition folder, named `v<N>-<description>.ipynb`. Each competition keeps one file per version.
2. **Import into Kaggle.** In Kaggle, use *File > Import Notebook* and upload the file. Kaggle's Monaco editor does not accept injected code, so importing is the reliable way to get a full notebook into the editor.
3. **Run.** Run all cells on Kaggle Notebooks (CPU). Check the printed local metric (OOF AUC or balanced accuracy).
4. **Quick Save.** Use *Save Version > Quick Save* so the notebook is versioned and its output (`submission.csv` or `submission.parquet`) is stored.
5. **Submit.** Open the saved version and use the *Submit to competition* panel. Note the public score.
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
- **Name That LLM:** `GroupKFold(n_splits=5)` with `groups=prompt_id`. The hidden test passages answer prompts that are not in train. A random split would put passages of the same prompt in both train and validation. The model would then learn prompt topic words and the local score would be too high. Grouping by prompt removes that leak and mimics the real test setup.

## Result logging

- One line per version in the results table of the competition README.
- Columns: version, what changed, local metric, public LB, date.
- A value that is not known yet is written as `pending`. Nothing is estimated.
- Local metric and public score are both kept, so a gap between them is visible.

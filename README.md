# Kaggle

Notebooks and pipelines for the Kaggle competitions I take part in, one folder per competition. Each folder holds one notebook per version, plus a README with the approach and a results log.

- Kaggle profile: https://www.kaggle.com/ajuarez93
- Site: https://www.ajuarez93.com
- Author: José Alfonso Guerrero Juárez

## Competitions

| Competition | Folder | Deadline | Metric | Best public score | Status |
|---|---|---|---|---|---|
| [Playground Series S6E12: Predicting Employee Attrition](https://www.kaggle.com/competitions/playground-series-s6e12) | [`playground-series-s6e12/`](playground-series-s6e12/) | 2026-12-31 | ROC AUC | 0.83669 (v1) | Active. v2 (LightGBM + CatBoost blend) pending |
| [Name That LLM](https://www.kaggle.com/competitions/name-that-llm) | [`name-that-llm/`](name-that-llm/) | 2027-01-13 | Balanced accuracy | pending | Active. v1 pending |

## How this repo is organised

```
kaggle/
├── README.md                     this file
├── docs/
│   ├── workflow.md               end-to-end workflow and validation rules
│   └── tooling.md                libraries used and the settings that matter
├── playground-series-s6e12/
│   ├── README.md                 problem, approach, results log
│   ├── v1-lgbm-baseline.ipynb
│   └── v2-lgb-catboost-blend.ipynb
└── name-that-llm/
    ├── README.md
    └── v1-tfidf-logreg.ipynb
```

- One folder per competition, named after the Kaggle competition slug.
- One notebook per version, named `v<N>-<short-description>.ipynb`. Old versions stay in the repo.
- Each competition README has a results table with one line per version.
- Public notebooks are published under Apache 2.0.

## Documentation

See [`docs/`](docs/): [workflow](docs/workflow.md) and [tooling](docs/tooling.md).

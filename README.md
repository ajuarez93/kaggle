# Kaggle

Notebooks and pipelines for the Kaggle competitions I take part in, one folder per competition. Each folder holds one notebook per version, plus a README with the approach and a results log.

- Kaggle profile: https://www.kaggle.com/ajuarez93
- Site: https://www.ajuarez93.com
- Author: José Alfonso Guerrero Juárez

## Competitions

| Competition | Folder | Deadline | Metric | Best public score | Status |
|---|---|---|---|---|---|
| [Playground Series S6E12: Predicting Employee Attrition](https://www.kaggle.com/competitions/playground-series-s6e12) | [`playground-series-s6e12/`](playground-series-s6e12/) | 2026-12-31 | ROC AUC | 0.83791 (v3) | Active. v2 did not improve on v1. v3 (target-encoding GLM-start boosting) improved the public score from 0.83669 to 0.83791 |
| [Name That LLM](https://www.kaggle.com/competitions/name-that-llm) | [`name-that-llm/`](name-that-llm/) | 2027-01-13 | Balanced accuracy | 0.438 (v3) | Active. v3 (open pool + hashed TF-IDF + SGD) scored 0.438; v2 DeBERTa did not beat v1. v4 (Qwen3-4B-Base + LoRA on SageMaker) is training, score pending |
| [Novartis - Breast Cancer Progression Prediction](https://www.kaggle.com/competitions/novartis-breastcancer) | [`novartis-breastcancer/`](novartis-breastcancer/) | 2027-03-18 | Stratified C-index (Harrell) | 0.70 (v3) | Active. v1 (aggregates + XGBoost survival:cox) scored 0.69, v2 (trend features) 0.68. v3 (compact clinical Cox + XGBoost, ranks within study type) scored 0.70. v4 (three-model ensemble, CatBoost added) equals v3 within noise and was not submitted |
| [PetFinder.my - AI Fur Good (PawTrust)](https://www.kaggle.com/competitions/petfinder-ai-fur-good) | [`petfinder-ai-fur-good/`](petfinder-ai-fur-good/) | 2027-02-28 | Hackathon rubric (no leaderboard) | n/a | Active. v1 (embeddings, photo coach, species) and v2 (urgency, reused-photo detector) meet their targets except strong-crop duplicates (recall 0.75 at 60% crop); text anomaly and the app are next |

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
│   ├── v2-lgb-catboost-blend.ipynb
│   └── v3-te-glm-start-boosting.ipynb
├── name-that-llm/
│   ├── README.md
│   ├── v1-tfidf-logreg.ipynb
│   ├── v2-deberta-v3-base.ipynb
│   ├── v3-blend-tfidf-deberta.ipynb      superseded by the open-pool v3
│   ├── v3-open-pool-tfidf-sgd.ipynb
│   ├── v4-qwen3-lora-inference.ipynb
│   ├── local/                            data preparation and MLX attempt for v4
│   └── sagemaker/                        SageMaker training launcher and adapter fetch for v4
└── novartis-breastcancer/
    ├── README.md
    ├── v1-cox-xgb-survival.ipynb
    ├── v2-cox-trends-seeds.ipynb
    ├── v3-compact-clinical-cox.ipynb
    └── v4-three-model-study-ranks.ipynb
```

- One folder per competition, named after the Kaggle competition slug.
- One notebook per version, named `v<N>-<short-description>.ipynb`. Old versions stay in the repo.
- Each competition README has a results table with one line per version.
- Public notebooks are published under Apache 2.0.

## Documentation

See [`docs/`](docs/): [workflow](docs/workflow.md) and [tooling](docs/tooling.md).

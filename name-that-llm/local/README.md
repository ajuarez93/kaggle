# Local training (Mac M2 Max, 32 GB) for Name That LLM v4

1. `python3 prepare_lora_data.py --per-class 20000` → `data/{train,valid,test}.jsonl` (prompt/completion pairs; validation = official rows of held-out prompts).
2. `mlx_lm.lora -c lora_qwen3_4b.yaml` → LoRA adapter in `/Volumes/PortableSSD/dev/kaggle-data/adapters/` (base model `mlx-community/Qwen3-4B-Base-4bit`).
3. `mlx_lm.fuse` or keep the adapter; score `data/valid.jsonl` locally with `score_valid.py` (balanced accuracy on the 540 held-out rows) before uploading.
4. Upload the adapter as a public Kaggle dataset (`kaggle datasets create`), attach it plus the base model to the inference notebook `v4-qwen3-lora-inference.ipynb`, submit.

Loss is masked to the completion, so the model only learns to emit the model name; inference ranks the 18 candidate names by log-likelihood instead of free generation.

The local MLX run was stopped to keep the Mac free. Final v4 training ran on SageMaker (see `../sagemaker/` and the v4 section of `../README.md`).

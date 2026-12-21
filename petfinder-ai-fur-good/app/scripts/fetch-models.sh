#!/usr/bin/env bash
# Puts the browser model in public/models/ (gitignored; model binaries are not committed).
#
# Source: Kaggle kernel ajuarez93/pawtrust-v1-embeddings-photo-coach-species, output
# `effb0_features.onnx` (EfficientNet-B0 ImageNet features, 1,280-d, fp32, 16.0 MB, opset 17,
# input `image` [N,3,224,224] float32, output `embedding` [N,1280]).
# The fp16 copy served here was made with onnxconverter-common
# (`convert_float_to_float16(model, keep_io_types=True)`): 8.0 MB, cosine to the fp32
# embedding >= 0.99997 on 34 competition photos (mean 0.99999). Inputs/outputs stay float32.
#
# Usage: bash scripts/fetch-models.sh            # downloads the kernel output with the Kaggle CLI
#        bash scripts/fetch-models.sh <dir>      # uses an existing kernel-output directory
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p public/models
SRC="${1:-}"
if [ -z "$SRC" ]; then
  SRC="$(mktemp -d)"
  kaggle kernels output ajuarez93/pawtrust-v1-embeddings-photo-coach-species -p "$SRC"
fi
if [ -f "$SRC/effb0_features_fp16.onnx" ]; then
  cp "$SRC/effb0_features_fp16.onnx" public/models/
else
  echo "fp16 file not in $SRC; converting from fp32 (needs python with onnx + onnxconverter-common)"
  python3 - "$SRC/effb0_features.onnx" public/models/effb0_features_fp16.onnx <<'PY'
import sys, onnx
from onnxconverter_common import float16
m = onnx.load(sys.argv[1]); onnx.save(float16.convert_float_to_float16(m, keep_io_types=True), sys.argv[2])
PY
fi
ls -la public/models/

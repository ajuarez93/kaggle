#!/usr/bin/env bash
# Uploads the index bundle the Lambda loads at cold start to s3://<UploadsBucket>/index/.
#   scripts/upload_index.sh <UploadsBucket> <v4-out dir> <v1-out dir> [aws profile]
# v4-out: index_vectors_multicrop_int8.npz, index_phash_multicrop.csv
# v1-out: pca128.npz, index_adoption.csv, index_pawpularity.csv, effb0_features.onnx (fp32)
set -euo pipefail
BUCKET="${1:?UploadsBucket}"; V4="${2:?v4-out dir}"; V1="${3:?v1-out dir}"; PROFILE="${4:-}"
AWS=(aws); [ -n "$PROFILE" ] && AWS=(aws --profile "$PROFILE")
for f in index_vectors_multicrop_int8.npz index_phash_multicrop.csv; do
  "${AWS[@]}" s3 cp "$V4/$f" "s3://$BUCKET/index/$f"
done
for f in pca128.npz index_adoption.csv index_pawpularity.csv effb0_features.onnx; do
  "${AWS[@]}" s3 cp "$V1/$f" "s3://$BUCKET/index/$f"
done
"${AWS[@]}" s3 ls "s3://$BUCKET/index/"

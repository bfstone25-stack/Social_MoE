#!/usr/bin/env bash
# training/run_pipeline.sh
# Full Social-MoE training pipeline:
#   1. Generate datasets (downloads from HuggingFace)
#   2. Train NormExpert adapter
#   3. Train CoordExpert adapter
#   4. Save benchmark
set -euo pipefail

PROJ_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON=~/miniconda3/envs/hsm_lcr/bin/python
MLFLOW_URI="${MLFLOW_TRACKING_URI:-http://localhost:5000}"

echo "=================================================="
echo " Social-MoE Training Pipeline"
echo " Project: $PROJ_DIR"
echo " Python:  $PYTHON"
echo " MLflow:  $MLFLOW_URI"
echo "=================================================="

cd "$PROJ_DIR"

# Step 1: Generate training data
echo ""
echo "[step 1/3] Generating training data..."
$PYTHON training/generate_training_data.py \
    --out_dir training/data \
    --n_samples 2000

# Step 2: Generate benchmark
echo ""
echo "[step 2/3] Generating Social-Arena benchmark..."
$PYTHON benchmark/social_arena.py

# Step 3: Train experts
echo ""
echo "[step 3/3] Training expert sub-models..."
$PYTHON training/train_experts.py \
    --train_path training/data/train.jsonl \
    --val_path   training/data/val.jsonl \
    --out_dir    training/outputs \
    --base_model "TinyLlama/TinyLlama-1.1B-Chat-v1.0" \
    --max_steps  200 \
    --experts    NormExpert CoordExpert

echo ""
echo "=================================================="
echo " Training complete!"
echo " Expert adapters saved under training/outputs/"
echo "=================================================="

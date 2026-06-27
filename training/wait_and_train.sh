#!/usr/bin/env bash
# Wait for HSM training to finish (train_hsm tmux session gone), then train Social-MoE experts
set -euo pipefail

PROJ_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON=~/miniconda3/envs/hsm_lcr/bin/python
LOG="$PROJ_DIR/training/train.log"

echo "[wait] Checking if train_hsm is still running..."
while tmux has-session -t train_hsm 2>/dev/null; do
    echo "[wait] HSM training still active. Checking GPU..."
    GPU_FREE=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | head -1)
    echo "[wait] GPU free: ${GPU_FREE}MiB. Waiting 5 minutes..."
    sleep 300
done

echo "[wait] train_hsm session gone. Waiting 60s for GPU to cool down..."
sleep 60

echo "[train] Starting Social-MoE expert training..."
cd "$PROJ_DIR"
$PYTHON training/train_experts.py \
    --train_path training/data/train.jsonl \
    --val_path   training/data/val.jsonl \
    --out_dir    training/outputs \
    --base_model "TinyLlama/TinyLlama-1.1B-Chat-v1.0" \
    --max_steps  200 \
    --experts    NormExpert CoordExpert 2>&1 | tee "$LOG"

echo "[done] Training complete. Check $LOG"

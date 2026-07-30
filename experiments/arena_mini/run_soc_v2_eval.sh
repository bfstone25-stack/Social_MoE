#!/usr/bin/env bash
# Re-run the deterministic hard SOC v2 suite with an isolated, auditable
# result/cache pair.  This is evaluation only; it never creates or trains an
# adapter.  JSONL checkpoints make it safe for the bounded WSL GPU queue.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONDA_ROOT="${CONDA_ROOT:-/root/miniconda3}"
MODEL="${MODEL:-unsloth/Qwen2.5-7B-Instruct-bnb-4bit}"
RESULTS="${RESULTS:-$SCRIPT_DIR/results/soc_v2_3.jsonl}"
CACHE_PATH="${CACHE_PATH:-$SCRIPT_DIR/cache/soc_v2_3_cache.jsonl}"
MANIFEST_PATH="${MANIFEST_PATH:-${RESULTS}.manifest.json}"
SERVER_PID=""

mkdir -p "$(dirname "$RESULTS")" "$(dirname "$CACHE_PATH")"

cleanup() {
  if [ -n "$SERVER_PID" ] && kill -0 "$SERVER_PID" 2>/dev/null; then
    kill "$SERVER_PID" 2>/dev/null || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

if [ ! -f "${RESULTS}.run.txt" ]; then
  {
    printf 'kind=hard-soc-%s-eval\n' "${SOC_TASK_SUITE:-v2}"
    printf 'git_commit=%s\n' "$(git -C "$SCRIPT_DIR/../.." rev-parse HEAD)"
    printf 'model=%s\n' "$MODEL"
    printf 'task_suite=%s\n' "${SOC_TASK_SUITE:-v2}"
    printf 'generator_seed=%s\n' "${SOC_GENERATOR_SEED:-default}"
    printf 'benchmark_version=%s\n' "${BENCHMARK_VERSION:-v2.3}"
    printf 'methods=%s\n' "${SOC_METHODS:-autogen,generative_agents,social_moe}"
    printf 'eval_protocol_version=%s\n' \
      "${EVAL_PROTOCOL_VERSION:-v2.3-answer-last-unbounded}"
    printf 'answer_first=%s\n' "${ANSWER_FIRST:-0}"
    printf 'started_at=%s\n' "$(date --iso-8601=seconds)"
    printf 'training_started=false\n'
  } > "${RESULTS}.run.txt"
fi

source "$CONDA_ROOT/etc/profile.d/conda.sh"
conda activate unsloth
cd "$SCRIPT_DIR"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export PYTHONUNBUFFERED=1

MODEL="$MODEL" nohup python llm_server.py > "${RESULTS}.server.log" 2>&1 &
SERVER_PID=$!

for _ in $(seq 1 90); do
  if curl -fsS --max-time 3 http://127.0.0.1:8008/ 2>/dev/null | grep -q '"ok"'; then
    break
  fi
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    tail -n 80 "${RESULTS}.server.log" >&2 || true
    exit 3
  fi
  sleep 5
done

if ! curl -fsS --max-time 3 http://127.0.0.1:8008/ 2>/dev/null | grep -q '"ok"'; then
  echo "SOC v2 evaluation server did not become ready" >&2
  exit 4
fi

RESULTS="$RESULTS" CACHE_PATH="$CACHE_PATH" MANIFEST_PATH="$MANIFEST_PATH" \
  python run_soc_v2.py

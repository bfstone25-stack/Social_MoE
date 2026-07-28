#!/usr/bin/env bash
# Run one or more bare-backbone ENG phases as a bounded, resumable evaluation.
# Usage: ./run_eng_eval.sh recovery
#        RESULTS=results/eng_main_v2.jsonl ./run_eng_eval.sh main robust
set -euo pipefail

if [ "$#" -eq 0 ]; then
  echo "usage: $0 <run_eng.py phase> [...]" >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONDA_ROOT="${CONDA_ROOT:-/root/miniconda3}"
MODEL="${MODEL:-unsloth/Qwen2.5-7B-Instruct-bnb-4bit}"
PHASE_LABEL="$(IFS=_; echo "$*")"
RESULTS="${RESULTS:-$SCRIPT_DIR/results/eng_${PHASE_LABEL}_v2.jsonl}"
CACHE_PATH="${CACHE_PATH:-$SCRIPT_DIR/cache/eng_${PHASE_LABEL}_v2_cache.jsonl}"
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
    printf 'kind=bare-backbone-eng-eval\n'
    printf 'git_commit=%s\n' "$(git -C "$SCRIPT_DIR/../.." rev-parse HEAD)"
    printf 'model=%s\n' "$MODEL"
    printf 'phases=%s\n' "$*"
    printf 'code_execution_sandbox=linux-user-mount-net-v1\n'
    printf 'attention_mask=explicit-v1\n'
    printf 'started_at=%s\n' "$(date --iso-8601=seconds)"
    printf 'training_started=false\n'
  } > "${RESULTS}.run.txt"
fi

# Do not source ``bin/activate`` here: a sourced script inherits this
# wrapper's positional arguments, so a phase such as ``recovery`` is treated
# as the Conda environment name.  Load Conda's shell function directly.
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
  echo "ENG evaluation server did not become ready" >&2
  exit 4
fi

RESULTS="$RESULTS" CACHE_PATH="$CACHE_PATH" python run_eng.py "$@"

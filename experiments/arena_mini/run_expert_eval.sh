#!/usr/bin/env bash
# Evaluate the two already-trained Arena LoRA experts without starting training.
# Designed for the bounded WSL GPU queue: JSONL and cache checkpoints make a
# timeout safe to resume on a later lease.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONDA_ROOT="${CONDA_ROOT:-/root/miniconda3}"
MODEL="${MODEL:-unsloth/Qwen2.5-7B-Instruct-bnb-4bit}"
RESULTS="${RESULTS:-$SCRIPT_DIR/results/eng_expert_v6.jsonl}"
CACHE_PATH="${CACHE_PATH:-$SCRIPT_DIR/cache/eng_expert_v6_cache.jsonl}"
MANIFEST_PATH="${MANIFEST_PATH:-${RESULTS}.manifest.txt}"
ADAPTER_A="${ADAPTER_A:-$HOME/models/lora/arena-expert-a}"
ADAPTER_B="${ADAPTER_B:-$HOME/models/lora/arena-expert-b}"
SERVER_PID=""
PHASES=("$@")
if [ "${#PHASES[@]}" -eq 0 ]; then
  PHASES=(expert)
fi

mkdir -p "$(dirname "$RESULTS")" "$(dirname "$CACHE_PATH")"
for adapter in "$ADAPTER_A" "$ADAPTER_B"; do
  if [ ! -d "$adapter" ]; then
    echo "Missing trained adapter: $adapter" >&2
    exit 2
  fi
done

cleanup() {
  if [ -n "$SERVER_PID" ] && kill -0 "$SERVER_PID" 2>/dev/null; then
    kill "$SERVER_PID" 2>/dev/null || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

if [ ! -f "$MANIFEST_PATH" ]; then
  {
    printf 'kind=existing-adapter-eval\n'
    printf 'git_commit=%s\n' "$(git -C "$SCRIPT_DIR/../.." rev-parse HEAD)"
    printf 'model=%s\n' "$MODEL"
    printf 'adapter_a=%s\n' "$ADAPTER_A"
    printf 'adapter_b=%s\n' "$ADAPTER_B"
    printf 'code_execution_sandbox=linux-user-mount-net-v1\n'
    printf 'attention_mask=explicit-v1\n'
    printf 'code_extraction=markdown-fence-eof-v2\n'
    printf 'phases=%s\n' "${PHASES[*]}"
    if [ -n "${TOM_REROUTE_POLICY:-}" ]; then
      printf 'tom_reroute_policy=%s\n' "$TOM_REROUTE_POLICY"
    fi
    printf 'started_at=%s\n' "$(date --iso-8601=seconds)"
    printf 'training_started=false\n'
  } > "$MANIFEST_PATH"
fi

source "$CONDA_ROOT/etc/profile.d/conda.sh"
conda activate unsloth
cd "$SCRIPT_DIR"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export PYTHONUNBUFFERED=1

MODEL="$MODEL" ADAPTERS="expert_a=$ADAPTER_A,expert_b=$ADAPTER_B" \
  nohup python llm_server.py > "${RESULTS}.server.log" 2>&1 &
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
  echo "Expert evaluation server did not become ready" >&2
  exit 4
fi

RESULTS="$RESULTS" CACHE_PATH="$CACHE_PATH" SEEDS="${SEEDS:-1,2}" \
  python run_eng.py "${PHASES[@]}"

#!/usr/bin/env bash
# Five-minute AI health sentinel for Social-MoE.
# The shell snapshot is bounded and cheap; every scheduled run invokes one
# Codex audit unless another audit is active or the short cooldown applies.
set -euo pipefail

PROJECT_DIR="${SOCIAL_MOE_PROJECT_DIR:-/Users/blazefrankstone/Projects/Social_MoE}"
STATE_DIR="${SOCIAL_MOE_SENTINEL_STATE_DIR:-$HOME/Library/Application Support/SocialMoESentinel}"
REMOTE="${SOCIAL_MOE_GPU_REMOTE:-blaze-win}"
REMOTE_EVENT_FILE="${SOCIAL_MOE_REMOTE_EVENT_FILE:-/root/projects/apps-suite/ops/completion-events.tsv}"
REMOTE_QUEUE_FILE="${SOCIAL_MOE_REMOTE_QUEUE_FILE:-/root/projects/apps-suite/ops/queue.txt}"
CODEX_BIN="${SOCIAL_MOE_CODEX_BIN:-/Applications/ChatGPT.app/Contents/Resources/codex}"
COOLDOWN_SECONDS="${SOCIAL_MOE_SENTINEL_COOLDOWN_SECONDS:-240}"
MAX_WAKES_PER_DAY="${SOCIAL_MOE_SENTINEL_MAX_WAKES_PER_DAY:-288}"

mkdir -p "$STATE_DIR"
lock_dir="$STATE_DIR/lock"
if ! mkdir "$lock_dir" 2>/dev/null; then
  lock_pid="$(cat "$lock_dir/pid" 2>/dev/null || true)"
  if [ -n "$lock_pid" ] && kill -0 "$lock_pid" 2>/dev/null; then
    exit 0
  fi
  rmdir "$lock_dir" 2>/dev/null || exit 0
  mkdir "$lock_dir" 2>/dev/null || exit 0
fi
printf '%s\n' "$$" > "$lock_dir/pid"
trap 'rm -f "$lock_dir/pid"; rmdir "$lock_dir" 2>/dev/null || true' EXIT

snapshot_file="$STATE_DIR/remote-snapshot.$$"
(
  printf '%s\n' \
    "event_file='$REMOTE_EVENT_FILE'" \
    "queue_file='$REMOTE_QUEUE_FILE'" \
    'tail -n 1 "$event_file" 2>/dev/null || true' \
    'printf "__QUEUE_LINES__\t"' \
    'wc -l < "$queue_file" 2>/dev/null || printf "0\n"' \
    | ssh -o BatchMode=yes -o ConnectTimeout=10 "$REMOTE" \
        wsl.exe -u root -- bash -s 2>/dev/null
) > "$snapshot_file" &
ssh_pid=$!
(
  sleep 20
  kill "$ssh_pid" 2>/dev/null || true
) 2>/dev/null &
watchdog_pid=$!
set +e
wait "$ssh_pid"
ssh_status=$?
set -e
kill "$watchdog_pid" 2>/dev/null || true
wait "$watchdog_pid" 2>/dev/null || true
if [ "$ssh_status" -ne 0 ]; then
  rm -f "$snapshot_file"
  exit 0
fi
remote_snapshot="$(cat "$snapshot_file")"
rm -f "$snapshot_file"

event_line="$(printf '%s\n' "$remote_snapshot" | awk -F '\t' '$1!="__QUEUE_LINES__" {print; exit}')"
queue_lines="$(printf '%s\n' "$remote_snapshot" | awk -F '\t' '$1=="__QUEUE_LINES__" {print $2}')"
event_line="${event_line:-NO_TERMINAL_EVENT}"
queue_lines="${queue_lines:-0}"

now="$(date +%s)"
check_id="$(printf 'health:%s' $((now / 300)) | shasum -a 256 | awk '{print $1}')"
last_check="$(cat "$STATE_DIR/last-event" 2>/dev/null || true)"
[ "$check_id" != "$last_check" ] || exit 0

last_wake="$(cat "$STATE_DIR/last-wake-epoch" 2>/dev/null || printf '0')"
if [ $((now - last_wake)) -lt "$COOLDOWN_SECONDS" ]; then
  exit 0
fi

today="$(date +%F)"
counter_file="$STATE_DIR/wakes-$today"
wakes="$(cat "$counter_file" 2>/dev/null || printf '0')"
if [ "$wakes" -ge "$MAX_WAKES_PER_DAY" ]; then
  exit 0
fi

log_file="$STATE_DIR/codex-$(date +%Y%m%d-%H%M%S).log"
last_message="$STATE_DIR/last-message.md"
prompt_file="$STATE_DIR/prompt.txt"

{
  printf '%s\n' \
    'You are the five-minute AI health sentinel for Social_MoE.' \
    'Audit the two-layer sentinel, shared WSL GPU queue, current GPU ownership, and research progress. Work autonomously but conservatively.' \
    '' \
    "Event TSV: $event_line" \
    "Queue lines now: $queue_lines" \
    '' \
    'Inspect docs/EXPERIMENT_LOG.md, docs/GPU_QUEUE_PROTOCOL.md, current dev code, WSL artifacts, and the latest result.' \
    'First determine whether the one-minute WSL mechanical sentinel is healthy, whether a queued job is progressing, whether a completed/failed artifact needs validation, and whether the RTX 3060 is idle despite a scientifically justified ready task.' \
    'Repair bounded sentinel/queue bugs when found. Never stop or preempt ComfyUI or another unrelated GPU owner.' \
    'While a GPU job is running, use CPU time to prepare an explicit success branch, failure branch, validation commands, next-arm preregistration draft, tests, and synchronization/enqueue commands. Do not wait for the GPU result before preparing both branches.' \
    'When a GPU job reaches a terminal state, validate first, apply the predeclared decision gate, and enqueue the justified successor immediately. If neither branch is scientifically justified, record the exact blocker and perform the CPU-side work needed to resolve it.' \
    'Prioritize delivery-level milestones and mechanism-level progress toward the paper claims. When complementary arms improve different observable cognitive structures, prefer a preregistered gold-blind router or consistency-based fusion over isolated prompt tweaking.' \
    'A strong positive result is not a stopping condition. Treat it as evidence for that arm only within the tested scope, then promptly prepare a frozen replication, paired ablation, external-validity suite with novel surface forms/transitions, or robustness stress test. If the required suite does not exist, build and test it on CPU during the current wake instead of merely reporting that it is missing.' \
    'A negative or mixed result must trigger subtype/error analysis and one preregistered mechanism-level successor when justified. Do not repeatedly rerun the same templates or tune directly on inspected answers.' \
    'If evidence justifies another eval-only experiment, pre-register exactly one high-information next arm, implement and test it on Linux/macOS, commit and push dev, sync it to WSL using the documented bundle method if GitHub fetch fails, and enqueue it through the shared FIFO.' \
    'Do not train or fine-tune. Do not alter benchmark gold labels, tune on hidden answers, claim paper-level reproduction without matching evidence, preempt another GPU process, or enqueue repetitive work merely to keep the GPU busy.' \
    'If everything is healthy or no scientifically justified next arm is ready, make no mutation and exit with a concise status. Do not manufacture GPU utilization.' \
    'Use ssh blaze-win followed by wsl.exe -u root -- bash -s. Preserve untracked Social_MoE.pdf and tmp/.' \
    'Bound this wake to one analysis/implementation cycle and one newly queued experiment.'
} > "$prompt_file"

printf '%s\n' "$check_id" > "$STATE_DIR/last-event"
printf '%s\n' "$now" > "$STATE_DIR/last-wake-epoch"
printf '%s\n' $((wakes + 1)) > "$counter_file"

"$CODEX_BIN" exec --ephemeral \
  --dangerously-bypass-approvals-and-sandbox \
  -C "$PROJECT_DIR" \
  -o "$last_message" \
  - < "$prompt_file" > "$log_file" 2>&1

#!/usr/bin/env bash
# Event-driven second-layer sentinel for Social-MoE.
# Polling is token-free. Codex runs only for a new terminal GPU event when the
# queue needs human-quality analysis (empty after success, or failed at head).
set -euo pipefail

PROJECT_DIR="${SOCIAL_MOE_PROJECT_DIR:-/Users/blazefrankstone/Projects/Social_MoE}"
STATE_DIR="${SOCIAL_MOE_SENTINEL_STATE_DIR:-$HOME/Library/Application Support/SocialMoESentinel}"
REMOTE="${SOCIAL_MOE_GPU_REMOTE:-blaze-win}"
REMOTE_EVENT_FILE="${SOCIAL_MOE_REMOTE_EVENT_FILE:-/root/projects/apps-suite/ops/completion-events.tsv}"
REMOTE_QUEUE_FILE="${SOCIAL_MOE_REMOTE_QUEUE_FILE:-/root/projects/apps-suite/ops/queue.txt}"
CODEX_BIN="${SOCIAL_MOE_CODEX_BIN:-/Applications/ChatGPT.app/Contents/Resources/codex}"
COOLDOWN_SECONDS="${SOCIAL_MOE_SENTINEL_COOLDOWN_SECONDS:-900}"
MAX_WAKES_PER_DAY="${SOCIAL_MOE_SENTINEL_MAX_WAKES_PER_DAY:-8}"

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
) &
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
[ -n "$event_line" ] || exit 0
queue_lines="${queue_lines:-0}"

event_id="$(printf '%s' "$event_line" | shasum -a 256 | awk '{print $1}')"
last_event="$(cat "$STATE_DIR/last-event" 2>/dev/null || true)"
[ "$event_id" != "$last_event" ] || exit 0

event_state="$(printf '%s\n' "$event_line" | awk -F '\t' '{print $2}')"
if [ "$event_state" = "DONE" ] && [ "$queue_lines" -gt 0 ]; then
  exit 0
fi

now="$(date +%s)"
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
    'You are the event-driven research sentinel for Social_MoE.' \
    'A Windows WSL GPU queue job reached a terminal event. Work autonomously but conservatively.' \
    '' \
    "Event TSV: $event_line" \
    "Queue lines now: $queue_lines" \
    '' \
    'Inspect docs/EXPERIMENT_LOG.md, docs/GPU_QUEUE_PROTOCOL.md, current dev code, WSL artifacts, and the latest result.' \
    'First validate the completed artifact and diagnose metric deltas and failure subtypes.' \
    'If evidence justifies another eval-only experiment, pre-register exactly one high-information next arm, implement and test it on Linux/macOS, commit and push dev, sync it to WSL using the documented bundle method if GitHub fetch fails, and enqueue it through the shared FIFO.' \
    'Do not train or fine-tune. Do not alter benchmark gold labels, tune on hidden answers, claim paper-level reproduction without matching evidence, preempt another GPU process, or enqueue repetitive work merely to keep the GPU busy.' \
    'If the result is invalid, the job failed, or no scientifically justified next arm is ready, leave the GPU queue unchanged and write a concise diagnosis to the final response.' \
    'Use ssh blaze-win followed by wsl.exe -u root -- bash -s. Preserve untracked Social_MoE.pdf and tmp/.' \
    'Bound this wake to one analysis/implementation cycle and one newly queued experiment.'
} > "$prompt_file"

printf '%s\n' "$event_id" > "$STATE_DIR/last-event"
printf '%s\n' "$now" > "$STATE_DIR/last-wake-epoch"
printf '%s\n' $((wakes + 1)) > "$counter_file"

"$CODEX_BIN" exec --ephemeral \
  --dangerously-bypass-approvals-and-sandbox \
  -C "$PROJECT_DIR" \
  -o "$last_message" \
  - < "$prompt_file" > "$log_file" 2>&1

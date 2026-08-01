#!/usr/bin/env bash
# Execute at most one shared GPU queue entry, fairly and with a bounded lease.
# Intended for a systemd timer / cron every few minutes on the GPU host.
#
# Exit 0 is complete and dequeues. Exit 124 is a timeout and rotates the job
# to the tail, where its JSONL/stage checkpoints let it resume later. Any other
# failure stays at the head for human diagnosis instead of being silently lost.
set -euo pipefail

HOME_DIR="${HOME:-/root}"
if [ -d "$HOME_DIR/projects/apps-suite/ops" ]; then
  DEFAULT_QUEUE_DIR="$HOME_DIR/projects/apps-suite/ops"
else
  DEFAULT_QUEUE_DIR="$HOME_DIR/Projects/apps-suite/ops"
fi
QUEUE_FILE="${GPU_QUEUE_FILE:-$DEFAULT_QUEUE_DIR/queue.txt}"
LOG_FILE="${GPU_QUEUE_LOG:-$DEFAULT_QUEUE_DIR/queue.log}"
EVENT_FILE="${GPU_QUEUE_EVENT_FILE:-$DEFAULT_QUEUE_DIR/completion-events.tsv}"
DEFAULT_LEASE_MINUTES="${GPU_DEFAULT_LEASE_MINUTES:-45}"
BUSY_UTILIZATION="${GPU_BUSY_UTILIZATION:-15}"
BUSY_MEMORY_MB="${GPU_BUSY_MEMORY_MB:-1500}"
# Optional command-line pattern for a user-authorized idle resident such as
# ComfyUI. It is ignored only while aggregate utilization and memory remain
# below the busy thresholds; every other compute PID still blocks the lease.
IGNORED_IDLE_PROCESS_PATTERN="${GPU_IGNORED_IDLE_PROCESS_PATTERN:-}"
CLAIM_FILE="${QUEUE_FILE}.claim"
# A non-timeout failure is retained at the FIFO head for inspection.  Record
# that exact head so the minute timer does not blindly relaunch it forever.
# Editing/removing the head automatically clears the hold on the next poll.
FAILED_HEAD_FILE="${QUEUE_FILE}.failed-head"
# Optional, WSL-only low-priority inference service.  It is stopped only when
# a queue entry has successfully claimed the lease, and restarted in cleanup.
# Any other busy GPU state remains non-preemptible.
GPU_IDLE_SERVICE="${GPU_IDLE_SERVICE:-}"
GPU_IDLE_SERVICE_TIMEOUT_SECONDS="${GPU_IDLE_SERVICE_TIMEOUT_SECONDS:-60}"
IDLE_SERVICE_STOPPED=0

mkdir -p "$(dirname "$QUEUE_FILE")" "$(dirname "$LOG_FILE")" "$(dirname "$EVENT_FILE")"
touch "$QUEUE_FILE" "$LOG_FILE" "$EVENT_FILE"
if ! command -v flock >/dev/null; then
  echo "flock is required (run this on the Linux GPU host)" >&2
  exit 3
fi

log() { printf '%s %s\n' "$(date --iso-8601=seconds)" "$*" >> "$LOG_FILE"; }

emit_event() {
  local state="$1"
  local status="$2"
  local command_b64
  command_b64="$(printf '%s' "$COMMAND" | base64 -w 0)"
  printf '%s\t%s\t%s\t%s\n' \
    "$(date --iso-8601=seconds)" "$state" "$status" "$command_b64" \
    >> "$EVENT_FILE"
}

queue_lock() { flock 9; }

claim_is_live() {
  [ -s "$CLAIM_FILE" ] || return 1
  local pid
  pid="$(awk -F '\t' 'NR == 1 { print $1 }' "$CLAIM_FILE")"
  [[ "$pid" =~ ^[1-9][0-9]*$ ]] && kill -0 "$pid" 2>/dev/null
}

release_claim() { rm -f "$CLAIM_FILE"; }

GPU_UTIL=""
GPU_MEM=""
gpu_is_busy() {
  read -r GPU_UTIL GPU_MEM < <(nvidia-smi --query-gpu=utilization.gpu,memory.used \
    --format=csv,noheader,nounits | head -1 | tr ',' ' ')
  GPU_UTIL="${GPU_UTIL//[!0-9]/}"
  GPU_MEM="${GPU_MEM//[!0-9]/}"
  if [ -z "$GPU_UTIL" ] || [ -z "$GPU_MEM" ]; then
    return 0
  fi
  [ "$GPU_UTIL" -gt "$BUSY_UTILIZATION" ] \
    || [ "$GPU_MEM" -gt "$BUSY_MEMORY_MB" ] \
    || gpu_has_blocking_compute_process
}

gpu_has_compute_process() {
  # WSL can report several GiB of driver-retained memory for a short period
  # after a CUDA process exits.  A PID is the authoritative signal here: do
  # not bypass an unknown compute process merely because the configured idle
  # service was stopped.
  nvidia-smi --query-compute-apps=pid --format=csv,noheader,nounits 2>/dev/null \
    | awk '/^[[:space:]]*[1-9][0-9]*[[:space:]]*$/ { found=1 } END { exit !found }'
}

gpu_has_blocking_compute_process() {
  local pid cmdline
  while read -r pid; do
    pid="${pid//[!0-9]/}"
    [ -n "$pid" ] || continue
    cmdline="$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null || true)"
    if [ -n "$IGNORED_IDLE_PROCESS_PATTERN" ] \
      && [[ "$cmdline" == *"$IGNORED_IDLE_PROCESS_PATTERN"* ]]; then
      continue
    fi
    return 0
  done < <(nvidia-smi --query-compute-apps=pid \
    --format=csv,noheader,nounits 2>/dev/null)
  return 1
}

if ! command -v nvidia-smi >/dev/null; then
  log "SKIP: nvidia-smi unavailable"
  exit 0
fi

JOB=""
{
  queue_lock
  if [ ! -s "$QUEUE_FILE" ]; then
    log "SKIP: queue empty"
    exit 0
  fi
  if claim_is_live; then
    log "SKIP: active claim $(cat "$CLAIM_FILE")"
    exit 0
  fi
  rm -f "$CLAIM_FILE"  # stale claim from a terminated worker
  JOB="$(head -n 1 "$QUEUE_FILE")"
  FAILED_JOB="$(head -n 1 "$FAILED_HEAD_FILE" 2>/dev/null || true)"
  if [ -n "$FAILED_JOB" ] && [ "$FAILED_JOB" = "$JOB" ]; then
    log "SKIP: failed queue head held for inspection"
    exit 0
  fi
  rm -f "$FAILED_HEAD_FILE"  # stale hold after an operator changed the head
  printf '%s\t%s\n' "$$" "$(date --iso-8601=seconds)" > "$CLAIM_FILE"
} 9>>"${QUEUE_FILE}.lock"

LEASE="$DEFAULT_LEASE_MINUTES"
COMMAND="$JOB"
if [[ "$JOB" =~ ^([1-9][0-9]*)$'\t'(.*)$ ]]; then
  LEASE="${BASH_REMATCH[1]}"
  COMMAND="${BASH_REMATCH[2]}"
fi

cleanup() {
  if [ "$IDLE_SERVICE_STOPPED" = "1" ]; then
    systemctl start "$GPU_IDLE_SERVICE" 2>/dev/null \
      && log "RESTORE: started idle service ${GPU_IDLE_SERVICE}" \
      || log "WARN: could not restore idle service ${GPU_IDLE_SERVICE}"
  fi
  release_claim
}
trap cleanup EXIT INT TERM

if gpu_is_busy; then
  if [ -n "$GPU_IDLE_SERVICE" ] && systemctl is-active --quiet "$GPU_IDLE_SERVICE"; then
    log "LEASE: stopping idle service ${GPU_IDLE_SERVICE} to acquire queued GPU slot"
    if systemctl stop "$GPU_IDLE_SERVICE"; then
      IDLE_SERVICE_STOPPED=1
      for _ in $(seq 1 "$GPU_IDLE_SERVICE_TIMEOUT_SECONDS"); do
        gpu_is_busy || break
        sleep 1
      done
    fi
  fi
  if gpu_is_busy; then
    if [ "$IDLE_SERVICE_STOPPED" = "1" ] && ! gpu_has_compute_process; then
      log "LEASE: accepting WSL driver-retained memory util=${GPU_UTIL}% mem=${GPU_MEM}MiB (no compute PID)"
    else
      log "SKIP: GPU busy util=${GPU_UTIL}% mem=${GPU_MEM}MiB"
      exit 0
    fi
  fi
fi

log "LEASE: acquired GPU util=${GPU_UTIL:-0}% mem=${GPU_MEM:-0}MiB"
log "START: lease=${LEASE}m command=${COMMAND}"

set +e
QUEUE_MANAGED_GPU=1 timeout --signal=TERM --kill-after=60s "${LEASE}m" \
  bash -lc "$COMMAND" >> "$LOG_FILE" 2>&1
STATUS=$?
set -e

{
  queue_lock
  # Do not modify a queue that an operator has manually changed at the head.
  if [ "$(head -n 1 "$QUEUE_FILE" 2>/dev/null || true)" != "$JOB" ]; then
    log "WARN: queue head changed while running; leaving queue untouched"
  elif [ "$STATUS" -eq 0 ]; then
    tail -n +2 "$QUEUE_FILE" > "${QUEUE_FILE}.next"
    mv "${QUEUE_FILE}.next" "$QUEUE_FILE"
    log "DONE: dequeued"
    emit_event "DONE" "$STATUS"
  elif [ "$STATUS" -eq 124 ]; then
    rm -f "$FAILED_HEAD_FILE"
    tail -n +2 "$QUEUE_FILE" > "${QUEUE_FILE}.next"
    printf '%s\n' "$JOB" >> "${QUEUE_FILE}.next"
    mv "${QUEUE_FILE}.next" "$QUEUE_FILE"
    log "LEASE-EXPIRED: rotated to queue tail"
    emit_event "LEASE_EXPIRED" "$STATUS"
  else
    printf '%s\n' "$JOB" > "${FAILED_HEAD_FILE}.next"
    mv "${FAILED_HEAD_FILE}.next" "$FAILED_HEAD_FILE"
    log "FAILED: exit=${STATUS}; kept at queue head"
    emit_event "FAILED" "$STATUS"
  fi
} 9>>"${QUEUE_FILE}.lock"

exit "$STATUS"

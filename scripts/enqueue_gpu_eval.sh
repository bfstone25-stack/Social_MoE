#!/usr/bin/env bash
# Add one resumable Social-Arena eval job to the shared GPU queue.
#
# Queue format is backwards-compatible with the existing plain-command queue:
#   <lease-minutes><TAB><command>
# A plain command receives the worker's default lease.
#
# Example (run on the Pop/Windows GPU host):
#   ./scripts/enqueue_gpu_eval.sh 45 \
#     'cd /home/frankstone/Projects/Social_MoE/experiments/arena_mini && ./arena_night_v2.sh'
set -euo pipefail

HOME_DIR="${HOME:-/root}"
if [ -d "$HOME_DIR/projects/apps-suite/ops" ]; then
  DEFAULT_QUEUE_FILE="$HOME_DIR/projects/apps-suite/ops/queue.txt"
else
  DEFAULT_QUEUE_FILE="$HOME_DIR/Projects/apps-suite/ops/queue.txt"
fi
QUEUE_FILE="${GPU_QUEUE_FILE:-$DEFAULT_QUEUE_FILE}"
LEASE_MINUTES="${1:-45}"
JOB_COMMAND="${2:-}"

if ! [[ "$LEASE_MINUTES" =~ ^[1-9][0-9]*$ ]]; then
  echo "lease-minutes must be a positive integer" >&2
  exit 2
fi
if [ -z "$JOB_COMMAND" ]; then
  echo "usage: $0 <lease-minutes> <command>" >&2
  exit 2
fi
if ! command -v flock >/dev/null; then
  echo "flock is required (run this on the Linux GPU host)" >&2
  exit 3
fi

mkdir -p "$(dirname "$QUEUE_FILE")"
touch "$QUEUE_FILE"

# Serialize only the append, never a GPU job's full execution.
{
  flock 9
  printf '%s\t%s\n' "$LEASE_MINUTES" "$JOB_COMMAND" >> "$QUEUE_FILE"
} 9>>"${QUEUE_FILE}.lock"

echo "queued: lease=${LEASE_MINUTES}m command=${JOB_COMMAND}"

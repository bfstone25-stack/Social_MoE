#!/usr/bin/env bash
set -euo pipefail

worker="${1:-scripts/run_gpu_queue_once.sh}"
test_dir="$(mktemp -d)"
trap 'rm -rf "$test_dir"' EXIT
fake_bin="$test_dir/bin"
mkdir -p "$fake_bin"

cat > "$fake_bin/nvidia-smi" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *utilization.gpu*) printf '0, 0\n' ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$fake_bin/nvidia-smi"

queue="$test_dir/queue.txt"
log="$test_dir/queue.log"
events="$test_dir/events.tsv"
printf '1\tfalse\n' > "$queue"

set +e
PATH="$fake_bin:$PATH" GPU_QUEUE_FILE="$queue" GPU_QUEUE_LOG="$log" \
  GPU_QUEUE_EVENT_FILE="$events" bash "$worker"
first_status=$?
set -e
[ "$first_status" -eq 1 ]
[ "$(wc -l < "$events")" -eq 1 ]
[ -s "$queue.failed-head" ]

PATH="$fake_bin:$PATH" GPU_QUEUE_FILE="$queue" GPU_QUEUE_LOG="$log" \
  GPU_QUEUE_EVENT_FILE="$events" bash "$worker"
[ "$(wc -l < "$events")" -eq 1 ]
grep -q 'SKIP: failed queue head held for inspection' "$log"

printf '1\ttrue\n' > "$queue"
PATH="$fake_bin:$PATH" GPU_QUEUE_FILE="$queue" GPU_QUEUE_LOG="$log" \
  GPU_QUEUE_EVENT_FILE="$events" bash "$worker"
[ ! -s "$queue" ]
[ ! -e "$queue.failed-head" ]
[ "$(wc -l < "$events")" -eq 2 ]

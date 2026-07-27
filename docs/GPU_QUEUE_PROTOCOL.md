# GPU queue protocol

Social-MoE experiments share a single Windows/Pop GPU with other projects.
Every GPU-consuming session must queue work instead of directly starting a
long-lived process.

## Rules

1. The queue is FIFO and is stored at
   `$HOME/Projects/apps-suite/ops/queue.txt` on the GPU host.
2. A job has a bounded lease. The default is 45 minutes, matching the observed
   upper bound for prior GPU tasks; use a 10–15 minute lease for diagnostic or
   pilot runs.
3. A lease expiry rotates the job to the queue tail. Arena JSONL records and
   `*.stage.done` files make this safe: the next lease resumes unfinished work.
4. Only an exit code of zero dequeues a job. Other failures remain at the head
   for inspection; they must not be silently discarded.
5. This round is eval-only. `arena_night_v2.sh` does not train unless
   `RUN_EXPERT_TRAINING=1` is explicitly supplied.

## On the GPU host

Install `scripts/run_gpu_queue_once.sh` alongside the shared queue runner and
invoke it from a systemd timer or cron every 5–10 minutes. The worker first
checks GPU utilization and memory, so it does not preempt a running inference
service.

Queue the current eval-only arena run with:

```bash
cd /home/frankstone/Projects/Social_MoE
./scripts/enqueue_gpu_eval.sh 45 \
  'cd /home/frankstone/Projects/Social_MoE/experiments/arena_mini && ./arena_night_v2.sh'
```

The current host has a `llama-server` using roughly 7 GB of VRAM. Until that
process releases the GPU (or an operator deliberately stops it), the worker
will log `SKIP: GPU busy` and leave the queue unchanged.

# GPU queue protocol

Social-MoE experiments share the Windows WSL GPU with other projects.  Pop is
reserved for production inference and must not run experiment queue workers.
Every GPU-consuming session must queue work instead of directly starting a
long-lived process.

## Rules

1. The queue is FIFO and is stored at
   `/root/projects/apps-suite/ops/queue.txt` on the Windows WSL GPU host.
2. A job has a bounded lease. The default is 45 minutes, matching the observed
   upper bound for prior GPU tasks; use a 10–15 minute lease for diagnostic or
   pilot runs.
3. A lease expiry rotates the job to the queue tail. Arena JSONL records and
   `*.stage.done` files make this safe: the next lease resumes unfinished work.
4. Only an exit code of zero dequeues a job. Other failures remain at the head
   for inspection and create a failed-head hold; the minute timer does not
   relaunch the unchanged command. Editing or removing that head clears the
   stale hold on the next poll. Failures must not be silently discarded.
5. This round is eval-only. `arena_night_v2.sh` does not train unless
   `RUN_EXPERT_TRAINING=1` is explicitly supplied.

## On the Windows WSL GPU host

Install `infra/systemd/social-moe-wsl-gpu-queue.{service,timer}` under
`/etc/systemd/system/`, run `systemctl daemon-reload`, then enable the timer
with `systemctl enable --now social-moe-wsl-gpu-queue.timer`. The worker first
checks GPU utilization and memory, so it does not preempt a running task.
On WSL, the queue service may temporarily stop the explicitly configured
low-priority `win-llm` service only after a queue job has claimed a lease; it
restores that service on exit.  It never stops an unknown GPU process.
WSL may retain CUDA memory briefly after the service exits; the worker accepts
that state only when `nvidia-smi` reports no remaining compute PID.
An explicitly configured `GPU_IGNORED_IDLE_PROCESS_PATTERN` may exempt a
user-authorized resident such as ComfyUI only while total GPU utilization and
memory remain below the normal busy thresholds. Unknown compute processes and
an actively rendering ComfyUI still block queue acquisition.

Queue the existing-adapter evaluation with:

```bash
cd /root/projects/Social_MoE-dev
./scripts/enqueue_gpu_eval.sh 45 \
  'cd /root/projects/Social_MoE-dev/experiments/arena_mini && ./run_expert_eval.sh'
```

This uses the two adapters already present under `~/models/lora/` and writes
to a new `eng_expert_v6.jsonl`; it never calls `train_expert.py`.  The broader
`arena_night_v2.sh` remains available only for a deliberately scheduled full
eval campaign.

For the deterministic hard SOC re-run, queue the separate base-model job
after the expert arm; it writes `soc_v2_3.jsonl` and a generator manifest:

```bash
cd /root/projects/Social_MoE-dev
./scripts/enqueue_gpu_eval.sh 45 \
  'cd /root/projects/Social_MoE-dev/experiments/arena_mini && ./run_soc_v2_eval.sh'
```

For the deterministic dropout/recovery arm, use the bare-backbone runner and
keep its JSONL separate from v1's random-dropout observations:

```bash
cd /root/projects/Social_MoE-dev
./scripts/enqueue_gpu_eval.sh 45 \
  'cd /root/projects/Social_MoE-dev/experiments/arena_mini && ./run_eng_eval.sh recovery'
```

Queue the corresponding clean main-method baseline separately.  It is a
resumable evaluation, not a training job:

```bash
cd /root/projects/Social_MoE-dev
./scripts/enqueue_gpu_eval.sh 45 \
  'cd /root/projects/Social_MoE-dev/experiments/arena_mini && ./run_eng_eval.sh main'
```

## Evidence gate after a queue lease

Partial JSONL output is a checkpoint, not an experimental conclusion.  Before
interpreting an arm, validate every completed artifact; the validator fails
closed on duplicated episodes, missing hidden-test fields, changed SOC gold
answers, or a changed benchmark manifest.

```bash
cd /root/projects/Social_MoE-dev/experiments/arena_mini
python validate_v2.py --expert results/eng_expert_v6.jsonl
python validate_v2.py --soc results/soc_v2_3.jsonl \
  --manifest results/soc_v2_3.jsonl.manifest.json
python report_v2.py \
  --expert results/eng_expert_v6.jsonl \
  --eng results/eng_recovery_v2.jsonl \
  --eng results/eng_main_v2.jsonl \
  --soc results/soc_v2_3.jsonl \
  --output results/REPORT_V2.md
```

`report_v2.py` reports only hidden-test generalization as ENG completion and
computes method deltas only on identical `(phase, task, seed)` pairs.  A
partially finished lease must remain labelled partial, even if its early rows
look favorable.

Model-authored Python is untrusted.  ENG runs require the Linux
user/mount/network namespace sandbox (`linux-user-mount-net-v1`); if it cannot
be created, the evaluator fails closed instead of running the submission as
the queue-service user.  Generation also requires `attention_mask=explicit-v1`
because Qwen's pad and EOS tokens coincide. `eng_expert_v3.jsonl` predates the
sandbox and `eng_expert_v4.jsonl` predates the explicit-mask correction; both
are diagnostic-only and must not be combined with v6 estimates.  v5 is also
diagnostic-only: it mishandles a model response that has a prose preamble and
an unterminated Python Markdown fence.  v6 records
`code_extraction=markdown-fence-eof-v2` in its manifest and is the first
eligible adapter-routing evidence version.

Until the active task releases the GPU (or an operator deliberately stops it),
the worker logs `SKIP: GPU busy` and leaves the queue unchanged.

## Two-layer sentinel

The WSL systemd timer is the token-free execution layer. It polls once per
minute, runs one bounded FIFO lease, and appends a terminal record to
`completion-events.tsv`. Polling, GPU checks, checkpointing, and queue
transitions do not invoke an LLM.

The macOS LaunchAgent
`infra/launchd/com.social-moe.codex-result-sentinel.plist` is the reasoning
layer. Every five minutes it runs one bounded Codex health audit; this consumes
tokens by design. A PID-aware single-instance lock prevents overlapping audits,
and the WSL snapshot has a 20-second hard timeout. Each wake is restricted to
one validation/analysis cycle and at most one newly pre-registered eval-only
arm. Automatic training and preemption of unrelated GPU owners are forbidden.

Every GPU lease uses a CPU shadow pipeline. While the lease runs, the reasoning
layer prepares validation commands, explicit success/failure decision branches,
the next-arm preregistration draft, relevant tests, and synchronization/enqueue
commands. On terminal completion it validates first, applies the predeclared
decision gate, and promptly queues the justified successor. A scientifically
unjustified branch remains empty rather than manufacturing utilization, but
its concrete blocker becomes immediate CPU-side work. Training remains
disabled unless separately authorized.

A strong positive gate advances only the tested arm and scope; it never ends
the pipeline by itself. The CPU shadow must next prepare a frozen replication,
paired ablation, novel-form external-validity suite, or robustness stress test.
If that suite is missing, constructing and testing it is the current CPU task,
not a reason to report an indefinite wait. Mixed or negative results similarly
feed one preregistered mechanism-level successor when justified, without
tuning on inspected answers.

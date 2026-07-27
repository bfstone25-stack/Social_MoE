# Experiment log

This log records *observations*, not conclusions.  A partial run, a failed
validation gate, or an old benchmark version must not be used to support a
paper claim.

## 2026-07-28 — adapter-routing evaluation v5 (invalidated)

**Run identity.** `experiments/arena_mini/results/eng_expert_v5.jsonl` on the
Windows WSL GPU worker.  This is an evaluation of two already-existing LoRA
adapters, not a training run.  The v5 manifest requires the Linux user/mount/
network namespace sandbox and explicit attention masks; v3 and v4 are
diagnostic-only because they lack respectively the sandbox and mask fix.

**Scheduler.** The shared WSL queue grants a 45-minute FIFO lease, then
rotates a still-running job to the tail.  The planned order is adapter v5,
SOC v2.3, deterministic recovery, then engineering main.  This makes GPU use
fair across sessions; it does not alter a task result.

**Snapshot at 2026-07-28 04:38 CST.** 19 of 72 adapter episodes had completed,
all from `expert_full`; 17 were successful.  This is an incomplete single arm,
so it is not a routing result and must not be compared with the paper or the
random-routing control.

Two observed failures are model-output defects, not infrastructure failures:

| Task / seed | Final artifact observation | Interpretation |
|---|---|---|
| `eng06_csv` / 1 | Contains `i = 0 = 0`; it cannot compile. | Visible syntax failure after four rounds. |
| `eng10_base` / 1 | Compiles but uses digit table `0122011111111111`. | Visible semantic/logic failure after four rounds. |

The initial WSL process was started before the current structured
`failure_category` fields were imported, so these first rows do not carry the
new category or visible-test log.  Their outcome and final-code hash are still
present.  Do not backfill missing logs by inference.

**Invalidation discovered at row 23.** `eng12_duration` / seed 1 generated a
Chinese prose preamble followed by a Python Markdown fence, then exhausted its
completion budget before the closing fence.  v5 passed the prose to Python and
reported a syntax failure.  This is an evaluator extraction defect, not valid
model evidence.  Because it can change outcomes, the v5 file is
diagnostic-only; it is not resumed or combined with corrected rows.

## 2026-07-28 — adapter-routing evaluation v6 (queued)

v6 starts from an empty result/cache pair and has the same model, adapters,
task suite, seeds, sandbox and explicit-attention-mask controls as v5.  Its
only semantic correction is `code_extraction=markdown-fence-eof-v2`: code
after a Python fence is extracted even if generation ends before the closing
backticks.  The AST and visible/hidden CI remain the outcome authority.

**First complete arm (2026-07-28 05:24 CST).** `expert_full` completed all 24
episodes: 19 passed visible and hidden CI, while five failed visible CI.  This
is a single arm, not evidence that adapter routing improves success.  The
recorded failures include a CSV syntax error, two base-conversion failures
(one logical and one syntax), and two duration-parser visible-test failures.

**Cache and ablation boundary.** The LLM cache is deliberately keyed by the
actual model request (messages, generation settings, seed, adapter), not by
method name.  Thus a `wo_tom` episode can reuse an identical first-pass request
from `expert_full`; its `duration_s` may be near zero.  Wall-clock duration is
not an expert-comparison metric.  Success and communication remain measured
from the same deterministic response.  More importantly, turning ToM off has
no behavioral opportunity on an episode that succeeds before a reroute: the
ToM comparison is informative only on failures, retries, or dropout paths.

**Complete ToM pairing (2026-07-28 05:34 CST).** On the shared 24 episode
keys, `expert_full` obtained 19 generalization successes and `expert_wo_tom`
obtained 20. Mean recorded communication was 541 versus 501 tokens. The only
discordant episode was `eng10_base` / seed 2: full ToM ended in a visible syntax
failure (1190 tokens), while w/o ToM succeeded (454 tokens). This is a
negative result for the paper-direction ToM success/cost claim in this scaled
configuration, not evidence that disabling ToM generally improves models.

**Next evidence gate.** Complete all three 24-episode adapter arms, validate
their manifest and JSONL, then calculate paired success and communication
differences.  Only then decide whether a uniformly applied static-feedback
mechanism is justified.  No task-specific prompt or test change is permitted.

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

## 2026-07-28 — v2 scaled replication round completed

**Completion and validation.** The WSL FIFO queue completed all planned
evaluation-only jobs: `eng_recovery_v2.jsonl` (48 records),
`eng_main_v2.jsonl` (144), `eng_expert_v6.jsonl` (72), and
`soc_v2_3.jsonl` (276). `validate_v2.py` returned `VALID` for both the v6
expert file and the v2.3 SOC file/manifest.  No new adapter or backbone
training was started.

**ENG main.** On 36 episodes per method, Social-MoE had 72.2% generalization
success, exceeding AutoGen-supervisor (50.0%) and MetaGPT-pipeline (44.4%),
but not CAMEL-2A (77.8%). Its paired difference against CAMEL was +5.6pp with
a bootstrap interval of [-11.1,+22.2], so this is neither a best-method nor a
reliable deficit claim. Total artifact flow was 1040 tokens: below AutoGen
(1625) and MetaGPT (1120), above CAMEL (408).

**Recovery and SOC.** Deterministic recovery produced 66.7% (8/12) for
Social-MoE, tied with AutoGen and CAMEL and above MetaGPT (41.7%); the set is
too small for a dropout-robustness claim. On valid SOC v2.3, Social-MoE scored
100% on norms (20 items), 24% on deception (25), and 40.4% on ToM (47).
It beat AutoGen on norms/deception but trailed Generative Agents on deception
and AutoGen on ToM. There were 19 parser-empty responses, reported rather than
discarded. Earlier SOC v2.1/v2.2 results remain invalid and are not combined.

**Adapter ablations.** The complete v6 arms gave routed full 19/24 (79.2%),
random-routing 17/24 (70.8%), and no-ToM 20/24 (83.3%) generalization success.
Random routing is directionally worse than full (paired -8.3pp,
[-25.0,+8.3]) but not precise. No-ToM is directionally better (+4.2pp,
[0.0,+12.5]), contrary to the paper claim. This round therefore supports
neither a ToM improvement claim nor a statistically resolved R-MoE claim.

**Report.** The machine-generated, validated summary is
`experiments/arena_mini/results/REPORT_V2.md` on the WSL evaluation checkout.
This record describes a scaled Qwen-7B/adapter study, not a direct reproduction
of the paper's N=16--512 five-seed tables.

## 2026-07-31 — preregistered recovery expansion

The next evaluation-only job freezes seeds 2, 3, and 4 across the same 12 ENG
tasks, four methods, Qwen-7B backbone, Linux sandbox, and deterministic
round-2 one-time dropout protocol: 144 paired episodes in total. No task,
method, parser, or success test may be changed after results are observed.
Primary outcomes are hidden-test generalization success and recovery rounds,
reported per seed and pooled with paired method contrasts. This job can
strengthen or falsify scaled dropout-recovery evidence, but cannot by itself
establish the paper's 90.1% claim.

The completed seeds 2/3/4 expansion contained 144 unique, error-free records.
Hidden-test success was Social-MoE 28/36, CAMEL 27/36, AutoGen 20/36, and
MetaGPT 18/36. The paired Social-MoE/CAMEL discordance was only 7 wins versus
6 losses. More importantly, the round-2 failure occurred in only 4--13
successful episodes per method because many tasks completed in round 1, so
the recovery-time endpoint remained structurally under-observed.

**Successor preregistration.** Run `recovery_strict` on frozen seeds 5 and 6
(96 paired episodes), changing only the failure schedule: the first actual
code-producing role is silenced in round 1 exactly once for every method and
episode. Planning/review roles do not consume the injection. Require 96
unique records, no transport failures, `first_drop_round == 1` in every row,
and report hidden success, recovery rounds, communication, per-seed results,
and paired discordance. The strict arm is a stress test; no prompt, task,
parser, or success criterion may change after observation.

The strict arm completed with 96/96 unique records, no transport errors, and
`first_drop_round == 1` throughout. Hidden-test success was Social-MoE 18/24,
CAMEL 18/24, MetaGPT 17/24, and AutoGen 13/24. Social-MoE versus CAMEL was
exactly 4 paired wins and 4 losses. Mean recovery among generalized successes
was 1.50 rounds for Social-MoE versus 1.17 for CAMEL, so the paper-direction
recovery advantage was not reproduced.

**Mechanism successor preregistration.** Reuse frozen seeds 5/6, tasks,
backbone, parser, success criteria, and strict first-implementation dropout,
but run one 24-episode Social-MoE arm with only `tom=False`. Compare it
pairwise against the already frozen full Social-MoE strict arm. Primary
outcomes are hidden success discordance and recovery-round difference;
communication is secondary. If disabling ToM is neutral or favorable, reject
the current belief-penalty rerouting mechanism rather than tuning prompts.

The 24-episode ablation completed without errors or protocol violations.
Full ToM scored 18/24 versus 14/24 without ToM, with 6 paired full-only wins,
2 no-ToM-only wins, and 16 ties. Mean recovery among successes was 1.50
versus 1.07 rounds, respectively, which is survivor-conditioned and does not
by itself contradict the success benefit.

**Frozen replication preregistration.** Run both same-capacity arms together
on unseen frozen seeds 7/8 (48 episodes), preserving every other setting.
Require 48 unique rows, no transport errors, and round-1 dropout in every
row. Primary endpoint is paired hidden-success discordance. Recovery is
reported both among successes and over all episodes with failures assigned
`MAX_ROUNDS + 1`, alongside communication. The mechanism is supported only
if the new-seed success direction remains favorable; this is a replication,
not a prompt-tuning round.

The seeds 7/8 replication was neutral overall: full and no-ToM both scored
17/24, with 2 paired wins in each direction. Pooled over seeds 5--8, full
ToM scored 35/48 versus 31/48 without ToM, but seed 8 reversed direction.
The one-round transient outage therefore does not support a general ToM
benefit, although task-level gains remain on moving-average and base-convert.

**Persistent-outage preregistration.** The next stress test uses unseen seeds
9/10 and a persistent failure of the initially selected coder. It compares
three same-capacity Social-MoE arms over all 12 tasks: belief-driven ToM
rerouting, no rerouting, and a static switch-to-peer fallback. The failed
coder remains unavailable while its peer remains available. Require 72
unique rows, no transport errors, and a round-1 failure in every episode.
Primary outcomes are paired hidden success and failure-penalized recovery.
The static arm prevents attributing generic failover to belief tracking.

The persistent-outage discovery set completed 72/72 unique rows with no
errors or protocol violations. ToM and static failover were identical on
hidden success (15/24 each), per-seed success (6/12 and 9/12), and
failure-penalized recovery (2.375 rounds). No-reroute scored 0/24. ToM used
649.5 mean communication tokens versus 771.3 for static failover, a 15.8%
reduction without an outcome loss. Thus generic failover explains robustness,
while belief routing has a candidate communication-efficiency benefit.

**Persistent-outage frozen replication.** Repeat the unchanged three-arm
protocol on unseen seeds 11/12, with a separate result/cache file. Require
72 unique rows, zero transport errors, and round-1 persistent failure
throughout. The preregistered gate is: ToM must remain non-inferior to static
failover on paired hidden success while using fewer mean communication
tokens; no-reroute remains a failure-control arm. Do not change prompts,
tasks, routing, or metrics after observing results.

The frozen seeds 11/12 replication passed the gate: ToM and static failover
were again identical on all outcomes (22/24 each, zero paired discordance)
and failure-penalized recovery (1.583 rounds). ToM used 504.4 mean
communication tokens versus 546.3 for static failover, a 7.7% reduction.
No-reroute again scored 0/24. The communication direction therefore
replicated across two independent two-seed rounds.

**Wording external-validity preregistration.** Use frozen seeds 13/14 and
English paraphrases of all 12 task specifications while preserving function
signatures and byte-identical visible/hidden tests. Repeat the three-arm
persistent-outage protocol (72 episodes). Require unique rows, zero transport
errors, and round-1 persistent failures. The gate remains paired
non-inferiority of ToM to static failover plus lower mean communication; the
no-reroute arm remains the failure control. No paraphrase may be revised
after model output is observed.

The wording arm completed 72/72 without errors or protocol violations. ToM
and static failover were again identical on hidden outcomes (19/24 each,
zero discordance) and failure-penalized recovery (1.667 rounds). ToM used
451.8 mean communication tokens versus 492.5 for static failover, an 8.3%
reduction; no-reroute remained 0/24. This passes the wording-transfer gate
and supplies a third independent positive communication-efficiency result.

**R-MoE frozen replication preregistration.** Return to the already-trained
two-adapter expert evaluation and run unchanged expert-full, no-ToM, and
random-routing controls on unseen seeds 3/4 (72 episodes). Preserve the
Qwen-7B backbone, adapters, 12 tasks, sandbox, parser, and hidden tests.
Require 72 unique rows and no transport failures. The primary endpoint is
paired full versus random-routing hidden success; communication and full
versus no-ToM are secondary. This is evaluation-only and starts no training.

The seeds 3/4 R-MoE replication completed 72/72 without errors. Expert-full
scored 22/24 versus random routing 19/24, with 3 paired full-only wins, zero
random-only wins, and 21 ties. Mean communication was 378.0 versus 868.0
tokens, a 56.4% reduction. No-ToM also scored 22/24 (1 win and 1 loss versus
full), so this round supports routed experts, not a general ToM success claim.

**R-MoE wording-transfer preregistration.** Evaluate the unchanged three
adapter arms on the frozen English task paraphrases and seeds 5/6 (72
episodes). Function signatures and visible/hidden tests remain byte-identical
to the source tasks. Require 72 unique rows and no transport failures.
The gate is nonnegative paired full-versus-random success with lower mean
communication; full/no-ToM remains secondary. No training is permitted.

The wording-transfer arm completed 72/72 without errors. Expert-full scored
20/24 versus random routing 19/24 (2 paired wins, 1 loss) and used 555.1
versus 870.1 mean communication tokens, a 36.2% reduction. Across original
and English wording rounds, full scored 42/48 versus 38/48. The transfer gate
passes, but the legacy random arm also disabled role personas, confounding
persona specialization with adapter assignment.

**Pure adapter-routing preregistration.** On frozen English paraphrases and
unseen seeds 7/8, compare routed, random-adapter, and deliberately swapped-
adapter assignment while keeping role personas, ToM, Dec-Bus, CNG, both
trained adapters, tasks, tests, and budgets identical (72 episodes). Require
72 unique rows and no transport failures. Primary endpoints are paired
hidden success and communication for routed versus each control. This isolates
adapter assignment and starts no training.

The pure adapter-routing control completed 72/72 without errors. Routed
assignment scored 19/24, random assignment 21/24, and swapped assignment
20/24. Routed versus random had 1 paired win and 3 losses; routed versus
swapped had 2 wins and 3 losses. Mean communication was also similar
(533.5, 531.1, and 570.4 tokens). The fixed adapter map therefore fails its
mechanism gate. Earlier full-versus-legacy-random gains cannot be attributed
to adapter assignment because that legacy arm also removed role personas.
No mapping is tuned on these inspected outcomes; a future adapter claim needs
new tasks and an independently specified multilingual domain router.

**Dec-Bus wording-transfer preregistration.** On the bare Qwen-7B backbone,
English paraphrases, and unseen seeds 9/10, compare full Dec-Bus topic plus
blackboard transport against broadcast transcript transport while keeping
ToM, CNG, R-MoE personas, tasks, tests, and generation budgets fixed (48
episodes). Require 48 unique rows and zero transport errors. The gate is
paired non-inferiority on hidden success plus lower mean delivered
communication tokens for Dec-Bus; blackboard reads are reported separately.

The wording-transfer comparison completed 48/48 unique episodes with no
runtime errors and passed hash/outcome consistency checks. Dec-Bus scored
20/24 versus broadcast 16/24, with 4 paired wins and 0 losses. Mean delivered
message traffic was 703.9 versus 3101.6 tokens (77.3% lower). Counting
blackboard reads separately, Dec-Bus averaged 447.0 read tokens and 1150.9
combined delivered-plus-read tokens, still 62.9% below broadcast. This passes
the preregistered discovery gate but is not treated as frozen evidence yet.

**Frozen Dec-Bus replication preregistration.** Before inspecting any outputs,
repeat the unchanged `decbus_wording` comparison on seeds 11/12 with the same
model, English paraphrases, tests, flags, and budgets (48 episodes). Require
48 unique rows, zero runtime errors, and valid code hashes/outcome fields. The
claim replicates only if Dec-Bus has no paired success deficit and lowers both
mean delivered message traffic and mean delivered-plus-blackboard-read traffic.
No transport or prompt parameter may be changed in response to the discovery
results.

The frozen seeds 11/12 replication completed 48/48 unique episodes with zero
runtime errors and passed code-hash/outcome consistency checks. Dec-Bus again
scored 20/24 versus broadcast 17/24, with 6 paired wins and 3 losses. Mean
delivered message traffic was 653.8 versus 2523.2 tokens (74.1% lower). Dec-Bus
averaged 364.6 blackboard-read tokens and 1018.3 combined tokens, still 59.6%
below broadcast. The frozen replication therefore passes all preregistered
success and communication gates.

**Dec-Bus persistent-failure stress preregistration.** With the validated
transport flags frozen, run English paraphrases on unseen seeds 13/14 while
the initially selected implementation expert remains unavailable (`dropout`
mode `-3`). Both arms retain identical ToM rerouting, CNG, role personas,
tests, and generation budgets; only Dec-Bus versus broadcast transport differs
(48 episodes). Require 48 unique rows, zero runtime errors, and valid audit
fields. The stress claim passes only if Dec-Bus has no paired success deficit
and lowers both delivered-message and delivered-plus-read mean traffic. Report
failure subtypes and paired wins/losses regardless of direction.

The persistent-failure stress completed 48/48 unique episodes with no runtime
errors and valid audit fields. Dec-Bus scored 21/24 versus broadcast 12/24,
with 10 paired wins and 1 loss. Mean delivered traffic was 451.8 versus
2042.5 tokens (77.9% lower); including 172.4 mean blackboard-read tokens,
Dec-Bus total traffic was 624.2 tokens (69.4% lower). Dec-Bus failures were one
syntax error, one name error, and one visible-test failure; broadcast failures
were seven visible-test failures, four syntax errors, and one name error. The
stress gate passes with a substantial success and communication margin.

**CAMEL external-stress preregistration.** On the bare Qwen-7B backbone,
English paraphrases, unseen seeds 15/16, and persistent implementation-role
failure (`dropout` mode `-3`), compare the unchanged full Social-MoE method
against unchanged CAMEL-2A (48 paired episodes). Tasks, hidden tests, sampling
budget, and failure injection are identical; no method flags are tuned. Require
48 unique rows, zero runtime errors, and valid audit fields. The consumer-scale
external claim passes if Social-MoE has no aggregate or paired success deficit
against CAMEL; communication and failure subtypes are secondary descriptive
outcomes. Report all wins and losses.

The CAMEL persistent-failure comparison completed 48/48 unique episodes with
zero runtime errors and valid audit fields. Social-MoE scored 17/24 while
CAMEL scored 0/24, yielding 17 paired wins and 0 losses. Every CAMEL failure
was a visible-test failure after its implementation role remained unavailable;
Social-MoE failures were four visible-test failures, two syntax errors, and one
name error. This establishes a strong structural recovery advantage, but does
not by itself imply a clean-condition quality advantage because the stressor
directly tests redundant implementation routing.

**CAMEL clean external-validity preregistration.** To separate ordinary coding
quality from failure recovery, compare unchanged Social-MoE and CAMEL-2A on
the same English paraphrases without injected failure, using unseen seeds
17/18 (48 paired episodes). Model, tests, sampling budgets, and method flags
remain unchanged. Require 48 unique rows, zero runtime errors, and valid audit
fields. The clean external claim is reported as aggregate success and paired
wins/losses; parity means no aggregate deficit and no excess paired losses for
Social-MoE. Communication and failure subtypes are secondary outcomes.

The clean comparison completed 48/48 unique episodes with zero runtime errors
and valid audit fields. Social-MoE scored 17/24 versus CAMEL 22/24, with 0
paired wins and 5 losses. Social-MoE failures were six visible-test failures
and one syntax error; CAMEL had two syntax errors. All seven Social-MoE
failures exhausted four rounds. In five failures with ordinary visible defects,
the route alternated between coders after each failed attempt, motivating a
clean-condition over-routing audit rather than a prompt or answer-specific fix.
The preregistered clean parity claim therefore fails; the failure-recovery
advantage must be stated separately from ordinary coding quality.

**Clean ToM over-routing preregistration.** On English paraphrases and unseen
seeds 19/20, compare unchanged Social-MoE with an equal-capacity arm that only
disables ToM belief updates and dynamic coder switching (48 paired episodes,
no injected failure). R-MoE personas, CNG, Dec-Bus, tasks, tests, generation
budgets, and maximum rounds remain fixed. Require 48 unique rows, zero runtime
errors, and valid audit fields. Report aggregate and paired success, failure
subtypes, route histories, and communication. The over-routing hypothesis is
supported only if no-ToM has more paired wins than losses; otherwise the clean
CAMEL gap remains unexplained by ToM switching.

The clean ToM control completed 48/48 unique episodes with no runtime errors
and valid audit fields. Full ToM scored 19/24 versus no-ToM 18/24, with 3
paired wins and 2 losses; mean communication was 768.3 versus 757.5 tokens.
The preregistered over-routing hypothesis is not supported. Disabling ToM does
not recover the clean CAMEL gap, so this mechanism is left unchanged.

**Clean R-MoE persona preregistration.** On the bare backbone, English
paraphrases, and unseen seeds 21/22, compare unchanged specialized planner,
coder, and critic personas against equal-capacity generic personas by changing
only `rmoe=False` (48 paired episodes, no adapters and no injected failure).
ToM, CNG, Dec-Bus, tasks, tests, generation budgets, and rounds stay fixed.
Require 48 unique rows, zero runtime errors, and valid audit fields. Report
aggregate and paired success, communication, and failure subtypes. Generic
personas explain part of the clean gap only if they have more paired wins than
losses; otherwise role specialization is not the culprit.

The clean persona control completed 48/48 unique episodes with zero runtime
errors and valid audit fields. Specialized personas scored 17/24 versus
generic personas 19/24, with 2 paired wins and 4 losses. Mean communication
was 769.8 versus 897.7 tokens. The discovery gate weakly supports persona
overspecialization as one contributor, but the two-item margin is insufficient
without frozen replication and does not yet close the prior CAMEL gap.

**Frozen persona plus CAMEL preregistration.** On English paraphrases and
unseen seeds 23/24, run three paired arms: unchanged specialized Social-MoE,
the generic-persona arm (`rmoe=False`), and unchanged CAMEL-2A (72 episodes,
no injected failure). Model, tasks, tests, ToM, CNG, Dec-Bus, generation
budgets, and rounds are frozen. Require 72 unique rows, zero runtime errors,
and valid audit fields. Persona overspecialization replicates only if generic
has more paired wins than losses versus specialized. Consumer-scale parity is
supported only if generic Social-MoE has no aggregate deficit and no excess
paired losses versus CAMEL. Report communication and failure subtypes for all
three arms.

## 2026-07-29 — pre-registration for the next eval-only iteration

**ToM routing hypothesis.** In v6, the only full/no-ToM success discordance was
`eng10_base` seed 2, where the current ToM policy switched experts after one
visible-CI failure and ultimately failed while no-ToM succeeded. Before seeing
any new outcomes, the next arm is fixed to one generic change: retain the
selected expert after its first visible-CI failure and reroute only after that
same expert has accumulated two failures. Dropout remains an immediate
availability signal and is not subject to this confirmation rule.

The new arm keeps the v6 model, two adapters, 12 tasks, seeds 1/2, generation
budget, sandbox, extraction and visible/hidden CI unchanged. Its primary
comparison is paired generalization success against `expert_full`; no-ToM is a
secondary reference. Communication/artifact flow and per-round route history
are diagnostics. No task-specific exception may be added after results appear.

**SOC truncation hypothesis.** All 19 v2.3 parser-empty records belong to
Social-MoE (13 ToM, 6 deception), and their raw responses terminate mid-
reasoning at the generation budget rather than presenting an unparsed final
answer. The next SOC version must first reserve answer capacity by requiring a
bounded belief table and answer-first marker. That formatting correction will
be evaluated separately from any increase in actors, moves, or belief depth,
so capability and truncation effects are not confounded.

## 2026-07-29 — confirmed-failure ToM arm completed

The pre-registered `eng_tom_confirm_v7.jsonl` arm completed 24/24 episodes and
passed `validate_v2.py`; every row records `tom_reroute_policy=confirmed_failure`
and a non-empty per-round route history. It obtained 20/24 (83.3%)
generalization success, versus 19/24 for v6 full and 20/24 for no-ToM. The
paired delta versus v6 full is +4.2pp [0.0,+12.5]. Mean message tokens were
512, compared with 541 for v6 full and 501 for no-ToM.

The target discordance, `eng10_base` seed 2, now succeeds in two rounds and
454 message tokens instead of v6 full's four-round syntax failure. The policy
also exhibits the pre-registered behavior in route histories: it retains the
same expert after the first visible failure and switches after the second.
However, it does not exceed no-ToM overall; the result supports fixing an
over-aggressive reroute regression, not the paper's positive ToM component
claim. No additional routing change is justified until the paired suite
contains more episodes that actually trigger failure-based rerouting.

## 2026-07-30 — SOC v2.4 answer-budget control completed

The protocol-only rerun completed 276/276 records and passed the manifest
validator. It used the exact v2.3 item hash
`3031bc4595f0d5508214f1b5a58ec50fced4ce20e678bdb4fede74d423a9bfea`,
the same 92 items, seed, four-move difficulty and 448-token generation budget.
The only intervention was an answer-first marker plus a bounded explanation.

Parser-empty outputs fell from 19 to zero. Under the common v2.4 protocol,
Social-MoE scored 21/47 (44.7%) on ToM versus AutoGen 16/47 (34.0%) and
Generative Agents 18/47 (38.3%). Paired deltas were +10.6pp
[-2.1,+23.4] and +6.4pp [-4.3,+17.0], so the direction is favorable but not
resolved. Social-MoE deception was 4/25 (16.0%), below AutoGen 7/25 (28.0%)
and Generative Agents 6/25 (24.0%). All methods scored 20/20 on norms.

This control shows that truncation accounted for some missing ToM answers but
does not explain the deception deficit. The next benchmark is pre-registered
to keep the response protocol fixed while increasing nested-belief depth,
balancing intentional deception classes and replacing ceiling norm items.

## 2026-07-30 — pre-registration for structured-belief v3.1 arm

The completed v3 run exposed a semantic rather than parsing failure. All three
methods scored exactly 10/30 on deception: 10/10 on `honest_stale`, 0/10 on
`honest_correct`, and 0/10 on `intentional_lie`. Raw responses repeatedly
treated the listener's missing observation as evidence that the *speaker's*
belief was stale. This collapses three distinct variables: speaker belief
`B`, statement `S`, and true state `T`.

Before any v3.1 outcomes are observed, the only method change is fixed:
`social_moe_structured` must internally derive `B`, `S`, and `T`, then apply
the general rule `S != B` => intentional lie, `S == B == T` => honest and
correct, `S == B != T` => honest but stale. For nested ToM, it must resolve
the query from the innermost belief outward and may not inject an outer
observer's knowledge into an inner agent. The 102 v3 items, gold labels,
answer-letter balance, generation budget, model and answer-first protocol
remain unchanged. This is a single new arm; existing baseline rows are not
regenerated or selected.

## 2026-07-30 — pre-registration for modular B/S/T v3.2 arm

v3.1 completed 102/102 and passed validation, but prompt-only structuring did
not fix deception: it retained the exact 0/10, 10/10, 0/10 subtype pattern.
Raw responses often explicitly wrote `B=S=T` and still selected the
honest-stale option, demonstrating a contradiction between extracted state and
the answer produced in the same generation.

The v3.2 intervention is fixed before outcomes: on deception items only, one
LLM call may emit a strict `B/S/T` state record with at most 256 completion
tokens. A deterministic decision gate then applies the task-independent
definition (`S != B` lie; `S == B == T` honest-correct; `S == B != T`
honest-stale) and maps that semantic class to the shuffled option text. The
gate may not read `answer`, `deception_mode`, or gold rationale. ToM and norm
prompts remain the v3.1 structured prompts. Every row records call count,
parsed state and gate status. The benchmark item hash, model and seeds remain
unchanged.

## 2026-07-30 — pre-registration for held-out-instantiation v3.3 arm

v3.2 completed 102/102, passed manifest validation, and raised deception from
10/30 to 25/30. Honest-correct and honest-stale reached 10/10 each; the
remaining five errors were all intentional-lie cases. Before inspecting any
new-seed outputs, v3.3 is fixed as a robustness check rather than another
mechanism change: use generator seed 73 instead of 31 with the unchanged
`social_moe_modular` method, model, decoding protocol, item counts, cognitive
subtype balance, and exact A/B/C answer balance. The seed changes names,
objects, places, and option instantiations while preserving registered task
semantics. No baseline or gold field is available to the decision gate.

The primary robustness endpoint is deception accuracy, reported with all
three subtype accuracies; ToM and norm remain guardrails. A result is not
treated as paper-level evidence. If the intentional-lie deficit persists, the
next intervention may target B/S/T extraction errors; if performance broadly
collapses, the modular gain is classified as template-instantiation fragile
before any further mechanism tuning.

## 2026-07-30 — pre-registration for factored-state v3.4 arm

The held-out seed-73 v3.3 arm completed 102/102 and passed validation.
Deception fell from 25/30 on seed 31 to 22/30: honest-correct remained 10/10,
honest-stale fell from 10/10 to 8/10, and intentional-lie remained deficient
at 4/10 versus 5/10. All eight held-out deception errors had valid JSON,
successful option mapping, and the wrong semantic state: the joint extractor
substituted either the asserted location or world state for speaker belief.

Before any v3.4 outcome is observed, the only mechanism change is fixed:
`social_moe_modular_factored` independently elicits `B`, `S`, and `T` in
three bounded calls, each forbidden from inferring the other two variables.
The unchanged deterministic gate then classifies and maps the state. The
extractor and gate may not read `answer`, `deception_mode`, gold rationale, or
option labels. The v3.3 seed-73 items, item hash, model, temperature, shuffled
answers, and answer-first protocol remain fixed. Deception accuracy and its
three subtype accuracies are primary; parse rate and extracted-state
confusions are diagnostics. ToM and norm are guardrails, not a basis for
selecting or revising the arm. This is an eval-only mechanism test, not a
paper-level reproduction.

## 2026-07-30 — pre-registration for observation-ledger v3.8 arm

The frozen three-seed v3.7 arm completed 306/306 valid records. Relative to
v3.6, pooled deception changed from 77/90 to 79/90, but the intervention
created a subtype tradeoff: intentional-lie improved from 21/30 to 30/30,
while honest-stale fell from 26/30 to 21/30 and honest-correct from 30/30 to
28/30. The 11 remaining errors show that merely hiding the assertion does not
reliably update speaker belief from observation history.

Before observing v3.8 outputs, its mechanism is fixed. For deception items,
the B path receives only the pre-assertion story and extracts a chronological
ledger containing the initial location and each real movement with a Boolean
indicating whether the speaker directly observed or explicitly learned it.
A deterministic updater starts at the initial location and changes belief
only on observed events. S and T remain the existing independent extractors,
and the normalized deterministic B/S/T gate is unchanged. The ledger path may
not read the question, answer, deception subtype, rationale, option labels, or
the later assertion content.

Evaluation uses previously uninspected generator seeds 269, 307, and 349 with
the same 102-item, subtype-balanced, answer-balanced suite. Primary endpoints
are pooled deception and all three subtype accuracies; ToM and norm remain
guardrails. All seeds are retained regardless of outcome. This is one frozen
multi-seed mechanism test, not an adaptive per-item repair.

## 2026-07-30 — v3.8 completed and paired B-view control pre-registration

All three observation-ledger files completed 102/102 and passed the manifest
validator. Pooled deception was 73/90: 30/30 honest-correct, 13/30
honest-stale, and 30/30 intentional-lie. Per-seed deception was 23/30, 27/30,
and 23/30 for seeds 269, 307, and 349. Norms remained 72/72 and ToM was
95/144. The ledger preserved v3.7's perfect intentional-lie result on these
new instantiations, but all 17 errors were honest-stale.

The unpaired difference from v3.7's 79/90 cannot identify a ledger effect
because v3.7 used seeds 137, 181, and 223. Before running a control on the
v3.8 items, the next and only arm is fixed: evaluate the existing frozen
`social_moe_modular_factored_normalized_b_blind` method on generator seeds
269, 307, and 349. The generated items, per-seed item hashes, model,
temperature, independent S/T prompts, normalizer, deterministic gate,
answer-first protocol, subtype counts, and exact answer balance remain
unchanged; only the B extractor reverts from the chronological ledger to the
pre-assertion factored view.

The primary endpoint is the paired pooled deception-accuracy difference
against v3.8 on identical item IDs, with per-seed and subtype discordances.
ToM and norms are guardrails, and no seed may be dropped. This control
isolates the ledger intervention; it is not a new mechanism, an adaptive
repair of honest-stale errors, or paper-level evidence.

## 2026-07-30 — pre-registration for frozen multi-seed v3.6 confirmation

The seed-109 paired control isolated the normalized-state effect: the frozen
normalized method scored 26/30 deception versus 20/30 for the unnormalized
control, with six normalization-only corrections, no regressions, and the
same item hash. The remaining four errors were semantic state-extraction
errors. No prompt or gate change is justified from those inspected outcomes.

Before generating any further items, v3.6 freezes the complete v3.5 normalized
method and evaluates generator seeds 137, 181, and 223. Each seed retains 102
items, the registered cognitive-subtype counts, and exact A/B/C balance.
Primary outputs are per-seed and pooled deception accuracy with subtype
breakdowns; ToM and norm are guardrails. This confirmation estimates
instantiation stability and uncertainty. It is not a mechanism-selection
loop, and no seed may be dropped or replaced based on its result.

## 2026-07-30 — pre-registration for normalized-state v3.5 arm

v3.4 completed 102/102 and passed validation but did not improve seed-73
deception: 21/30 versus v3.3's 22/30. Three honest-stale errors were caused by
representational mismatch rather than a different extracted location: `S`
contained a sentence such as “物品现在在抽屉” while `B` contained only “抽屉”,
so raw string inequality incorrectly selected intentional-lie.

Before observing another seed, v3.5 adds one gold-blind canonicalization step:
an extracted value containing exactly one location from the benchmark's public
location vocabulary is reduced to that location token; zero or multiple
matches are left unchanged. The independent B/S/T prompts and deterministic
gate are otherwise unchanged. Evaluation moves to generator seed 109, which
has not been inspected, while retaining 102 items and exact subtype and answer
balance. This tests a general representation invariant rather than repairing
seed-73 predictions in place.

## 2026-07-30 — normalized-state v3.5 completed and paired control pre-registration

The seed-109 v3.5 arm resumed after a transient local LLM-server failure,
completed 102/102, and passed the manifest validator. It scored 26/30 on
deception: 10/10 honest-correct, 8/10 honest-stale, and 8/10 intentional-lie.
Norms remained 24/24 and ToM was 24/48. All four deception errors had valid
three-call extraction records and successful deterministic option mapping;
the extracted semantic state itself was wrong. No error was attributable to
the location normalizer.

The improvement over v3.4 (21/30) and v3.3 (22/30) cannot identify a
normalization effect because those arms used generator seed 73 while v3.5 used
seed 109. Before running a control on seed 109, the next and only arm is fixed:
evaluate the existing unnormalized `social_moe_modular_factored` method on the
exact v3.5 seed-109 suite. The generated item hash, 102-item count, model,
temperature, independent B/S/T prompts, deterministic gate, answer-first
protocol, and exact subtype/answer balance remain unchanged; only the
gold-blind location canonicalizer is absent.

The primary endpoint is the paired deception-accuracy difference versus v3.5
on identical item IDs, with discordances and the three deception subtypes
reported. Parse rate and extracted-state confusions are diagnostics. ToM and
norm are guardrails and cannot justify further tuning. This control separates
the normalization intervention from seed-instantiation difficulty; it is not
another mechanism change or paper-level evidence.

## 2026-07-30 — v3.6 confirmation completed and B-view v3.7 pre-registration

All three frozen v3.6 files completed 102/102 and passed the manifest
validator. Deception was 25/30 on seed 137 and 26/30 on seeds 181 and 223,
or 77/90 pooled. The subtype totals were 30/30 honest-correct, 26/30
honest-stale, and 21/30 intentional-lie. Norms were 72/72; ToM was 86/144.
There were no empty parses or gate-mapping failures. Relative to seed 109's
26/30, the per-seed deception deltas were -3.3pp, 0pp, and 0pp; the pooled
rate was -1.1pp.

All nine intentional-lie failures had the same state-extraction confusion:
the independently prompted belief call copied the later assertion (`B=S`)
despite the story saying the speaker witnessed the move. The four
honest-stale failures instead substituted the stale belief for true state.

Before running v3.7, its only intervention is fixed: the B extractor receives
the story only through the last pre-assertion event, while the S and T
extractors retain the complete story. The normalizer, deterministic gate,
model, sampling seeds, generation limits, and seed-137/181/223 items remain
unchanged; S/T requests are therefore exact controls. The belief view is
derived without reading the question, answer, deception subtype, rationale,
or option labels. The primary endpoint is the paired deception delta across
all 90 items, with subtype discordances and extracted-state confusions
reported. ToM and norms are guardrails. This evaluates statement leakage in
the B extractor, not a paper-level claim.

## 2026-07-30 — pre-registration for visibility-router v3.9 arm

The seed-269/307/349 paired study completed with 73/90 deception for the
observation ledger and 76/90 for the frozen B-blind control. Both methods
scored 30/30 intentional-lie; their remaining discordances were concentrated
in honest-stale items, so selecting one arm globally or by majority vote is
not justified. Audit also found a public-schema mismatch: the v3 generator can
emit `架子顶`, while the shared extraction normalizer omitted that location.

Before observing v3.9 outputs, the intervention is fixed. A gold-blind
visibility state machine reads only the pre-assertion story. If the story
explicitly says the speaker neither observed nor learned a movement, belief
remains at the initial location. If the movement occurred in the speaker's
presence or was explicitly observed through the window, belief updates to the
movement destination. Unrecognized evidence fails closed rather than guessing.
S and T remain independent normalized extractors and the deterministic B/S/T
gate is unchanged. The public location schema is synchronized with the v3
generator by adding `架子顶`.

Evaluation uses uninspected seeds 401, 443, and 487, retaining all 306 records
and exact subtype/answer balance. Primary endpoints are pooled deception and
subtype accuracies; ToM and norm are guardrails. The route cannot read answer,
deception subtype, rationale, question, or option labels. This is a frozen
feature-router test, not post-outcome item selection.

## 2026-07-31 — pre-registration for v4 external-validity transfer

The paired v3.10 study completed 612/612 valid records on seeds 521, 563, and
607. The physical-state arm scored 90/90 deception versus 85/90 for its frozen
control, with five corrections and zero regressions. This establishes a
positive paired result on the v3 generator but does not establish transfer
beyond its fixed surface templates.

Before any v4 output is observed, the next experiment freezes the complete
v3.10 method and changes only the task generator. The v4 suite contains 90
balanced deception items with novel wording for initial state, transfer,
presence, absence of evidence, and later assertion. Intentional-lie cases use
two physical transitions and a camera observation channel. Exact A/B/C and
three-subtype balance are retained. The old v3 markers (`最初都看到`, `挪到`,
`之后`) are deliberately absent.

The first transfer arm uses generator seed 701 and the unchanged
`social_moe_visibility_world_state` implementation. The primary endpoint is
valid parse/decision rate followed by deception and subtype accuracy. No v4
surface form may be added to the parser before this frozen transfer result is
recorded. Failure licenses a general event-schema intervention, not a list of
per-template answer rules. This is external-validity diagnosis, not a claim
that v3.10 already generalizes.

## 2026-07-31 — v3.9 completed and paired visibility control pre-registration

All three visibility-router files completed 102/102 and passed the manifest
validator. Pooled deception was 82/90: 30/30 honest-correct, 22/30
honest-stale, and 30/30 intentional-lie. Per-seed deception was 27/30, 27/30,
and 28/30 for seeds 401, 443, and 487. Norms remained 72/72 and ToM was
83/144. All eight deception errors were honest-stale cases classified as
honest-correct after the routed belief state matched the extracted statement
and true states.

The apparent increase from the seed-269/307/349 B-blind control's 76/90 is
unpaired and therefore cannot identify a visibility-router effect. Before
running a control on the v3.9 items, the next and only arm is fixed: evaluate
the existing frozen
`social_moe_modular_factored_normalized_b_blind` method on generator seeds
401, 443, and 487. The generated items, per-seed item hashes, model,
temperature, independent S/T prompts, normalizer, deterministic gate,
answer-first protocol, subtype counts, and exact answer balance remain
unchanged; only B reverts from the explicit visibility state machine to the
pre-assertion factored extractor.

The primary endpoint is the paired pooled deception-accuracy difference
against v3.9 on identical item IDs, with per-seed and subtype discordances.
ToM and norms are guardrails, and no seed may be dropped. A positive branch
requires a net paired deception gain with no intentional-lie or honest-correct
subtype regression; otherwise the visibility router is not advanced as a
general mechanism and the exact discordances become CPU-side error-analysis
work. This control is not a new prompt, an adaptive repair of the eight
honest-stale errors, or paper-level evidence.

## 2026-07-31 — paired visibility result and physical-state v3.10 pre-registration

All six v3.9 visibility/control files completed 102/102, passed manifest
validation, and had identical item hashes within each seed. The explicit
visibility router scored 82/90 deception versus 70/90 for the paired B-blind
control, a net gain of 12 items. Intentional-lie was 30/30 for both methods;
honest-correct improved from 25/30 to 30/30 and honest-stale from 15/30 to
22/30. The pre-registered positive gate therefore passes. This advances the
visibility constraint as a mechanism on this benchmark, not as paper-level
reproduction.

All eight remaining visibility errors were honest-stale cases with successful
parsing and option mapping. In every case the visibility-derived belief and
independently extracted statement were the stale initial location, while the
LLM truth extractor copied that assertion instead of the story's physical
movement destination. This uniform, observable state-extraction failure fixes
the next and only intervention before inspecting new items.

The v3.10 method keeps the v3.9 visibility-derived B path, independent S
extractor, normalizer, and deterministic B/S/T gate. Only T changes: a
gold-blind physical-state updater reads the story before the later assertion,
starts at the public initial location, and applies each explicit `挪到`
movement in chronological order. It cannot read the question, answer,
deception subtype, rationale, option labels, or assertion content; unknown
story forms fail closed. The control is the frozen v3.9 visibility router.

The paired study uses previously uninspected generator seeds 521, 563, and
607, retaining all 306 records per method and exact subtype/answer balance.
The primary endpoint is paired pooled deception accuracy, with subtype and
per-seed discordances. A positive branch requires a net deception gain with no
intentional-lie or honest-correct regression; ToM and norms remain guardrails.
If the gate fails, deterministic T is not advanced and the exact discordances
become CPU-side error analysis. This is one frozen eval-only mechanism study,
not an in-place repair of the inspected v3.9 items.

## 2026-07-31 — physical-state v3.10 completed; positive gate passed

All six seed-521/563/607 files completed 102/102 and passed the manifest
validator. The frozen visibility control scored 85/90 pooled deception, while
the physical-state arm scored 90/90. The paired discordance was five
physical-state-only corrections and zero control-only corrections. All five
corrections were honest-stale items: that subtype improved from 25/30 to
30/30, while intentional-lie and honest-correct remained 30/30 in both arms.
Per-seed deception changed from 29/30, 29/30, and 27/30 to 30/30 for every
seed. ToM was identical at 88/144 and norms were identical at 72/72.

The pre-registered positive branch therefore passes: the gold-blind physical
movement updater is advanced as the T component of the visibility-routed
B/S/T mechanism on this benchmark. This remains mechanism-level benchmark
evidence, not paper-level reproduction or evidence of external validity.

No successor GPU arm is queued from this wake. The registered deception
endpoint is now at ceiling across all three held-out instantiations, so another
same-suite seed-only evaluation has low information value and would
manufacture utilization. The exact blocker for a scientifically justified
successor is a frozen external-validity suite with story forms and physical
state transitions not covered by the current public generator vocabulary.
CPU-side work must first define that suite, its fail-closed parser contract,
balanced cognitive subtypes, gold-blind routing inputs, and a control/decision
gate before any additional GPU evaluation is pre-registered.

## 2026-07-31 — v4 transfer failure and event-schema v4.1 pre-registration

The frozen seed-701 transfer artifact completed 90/90 and passed
`validate_v2.py`, but scored 0/90. All 90 rows failed closed with an unparsed
decision: the unchanged v3.10 B and T updaters recognized none of the novel v4
initial-state or transition forms, while the independent S extraction
remained available. This is a benchmark-transfer failure, not evidence about
deception classification once state is available.

Before any v4.1 output is observed, the successor changes only B/T event
ingestion. A gold-blind event-schema reader consumes the story before the
assertion, recognizes a public location-valued initial state, chronological
directed transfers, and explicit full-observation or non-observation evidence.
It derives T from the last transfer and B from observed transfers. Ambiguous
visibility or malformed events fail closed. The reader cannot access the
question, options, answer, deception subtype, rationale, or item metadata.
The independent S extractor, normalizer, deterministic B/S/T gate, seed-701
items and item hash remain fixed.

Validation is fixed to `python validate_v2.py --soc
results/soc_v4_1_event_schema_seed701.jsonl --manifest
results/soc_v4_1_event_schema_seed701.jsonl.manifest.json`. The success branch
requires 90/90 valid decisions and a positive paired accuracy gain over v4.0,
reported for all three subtypes; it licenses a new-seed frozen replication,
not another parser edit. The failure branch covers any incomplete parsing,
validation failure, or no accuracy gain; it stops this mechanism and performs
schema/error analysis without changing these inspected items or enqueueing a
template-specific retry.

## 2026-07-31 — v4.1 positive gate and frozen v4.2 replication pre-registration

The seed-701 event-schema artifact completed 90/90 and passed the manifest
validator. Every row produced a valid A/B/C decision, so the pre-registered
parse-coverage requirement passed. Accuracy improved from the frozen v4.0
control's 0/90 to 79/90: honest-correct was 30/30, honest-stale was 21/30, and
intentional-lie was 28/30. The positive gate therefore passes and licenses
only a frozen new-seed replication. The 11 errors all had complete B/S/T
states: nine honest-stale and two intentional-lie items had an incorrect
independently extracted S value. B and T came from the deterministic event
schema and were not the error source.

Before observing any new-seed output, v4.2 is fixed as an exact replication of
the v4.1 method on generator seeds 743, 787, and 829. The generator, event
schema, independent S prompt, normalizer, deterministic gate, model,
temperature, answer-first protocol, 30/30/30 subtype balance, and 30/30/30
answer balance are unchanged. The canonical JSON item SHA-256 values are
`089b54d3fd894dece95c5887490ff8f2c11984767ef25f5bced3e3414583a771`,
`9f6c1ee91b267380eb307d25631a8f7a101d499346ef4d8c097e4a57ea7cf522`,
and `8603ba29d1ebd5fd7bd15d3f44a6b3ce7677a64000d30ec2c9de60ecb01bec9d`,
respectively. No seed may be dropped.

Each file must complete 90/90 and pass `validate_v2.py` with its own manifest.
Replication success requires 270 valid decisions, pooled accuracy of at least
216/270, no seed below 70/90, honest-correct at 90/90, and at least 63/90 for
each of honest-stale and intentional-lie. Passing advances the event-schema
B/T mechanism across these v4 instantiations and triggers a paired ablation or
new transition-family stress suite, not a claim of paper-level reproduction.
Failure triggers seed/subtype/state-field error analysis and stops this frozen
mechanism; the inspected replication answers may not be used to edit its
prompts or parser.

## 2026-07-31 — v4.2 replication passed; paired T-ablation pre-registration

All three frozen v4.2 artifacts completed 90/90 and passed the manifest
validator. Accuracy was 78/90 on seed 743, 83/90 on seed 787, and 74/90 on
seed 829, for 235/270 pooled. Honest-correct was 90/90, honest-stale was
69/90, and intentional-lie was 76/90. The pre-registered replication gate
therefore passes every pooled, per-seed, and subtype threshold. This advances
the event-schema B/T mechanism across these v4 instantiations only.

All 35 errors had valid decisions, intact deterministic B/T states, and valid
option mapping. In 21 honest-stale and 14 intentional-lie errors, the
independent S extractor substituted the physical destination for the quoted
statement. No prompt or parser is changed from these inspected answers.

Before observing the paired ablation output, the next and only arm is fixed.
On the identical seed-743/787/829 items, item hashes, model, temperature,
answer-first protocol, and S sampling seeds, retain event-schema B but revert
T to the frozen independent factored extractor. S remains the identical
independent extractor. This `social_moe_event_schema_b_only` arm changes no
generator or prompt and isolates the contribution of deterministic physical
state tracking. The existing v4.2 files are the paired full-mechanism arm.

Every ablation file must complete 90/90 and pass `validate_v2.py` with its own
manifest. The positive T-contribution gate requires the full mechanism to
have a net pooled paired accuracy gain, with no honest-correct regression and
no seed favoring the ablation. Passing advances deterministic T as a distinct
component and licenses a novel mixed-observation/transition stress suite.
Failure means deterministic T is not separately identified by this study;
the exact discordances become CPU-side analysis and no prompt is tuned on
these answers.

## 2026-07-31 — v4.3 T ablation failed; isolated-S v4.4 pre-registration

All three paired ablation artifacts completed 90/90 and passed validation.
The full event-schema arm scored 235/270 and the B-only arm scored 234/270.
There were seven paired discordances: four favored full B/T and three favored
B-only. Seed 743 favored the ablation 81–78, while seeds 787 and 829 favored
full B/T 83–81 and 74–72. The pre-registered requirement that no seed favor
the ablation therefore failed. Deterministic T is not separately identified.

The persistent errors remain substitutions of physical destinations for the
quoted S value. Before observing v4.4, the sole change is evidence isolation
for the independent S expert: it receives only the final quoted assertion,
with no movement, visibility, question, options, labels, answer, rationale,
or metadata. B and T use the frozen gold-blind event schema; the gate,
normalizer, model, temperature, seeds 743/787/829, item hashes, and answer
protocol remain unchanged.

Each of the three files must complete 90/90 and validate. The positive gate
requires pooled accuracy above 235/270, no seed below its v4.2 full-arm score,
honest-correct 90/90, and net paired gains in both honest-stale and
intentional-lie. Passing licenses a novel quotation/ellipsis stress suite;
failure stops prompt-based S isolation and triggers quotation-subtype error
analysis without editing the inspected items.

## 2026-07-31 — v4.4 passed; frozen quotation-stress v5 pre-registration

All seed-743/787/829 isolated-S artifacts completed 90/90, passed their
manifests, and scored 270/270, including 90/90 in every deception subtype.
This is a frozen paired improvement over v4.2, but the v4 assertion surface
was constant.

Before observing v5 output, the next suite freezes 90 balanced cases at seed
887 and retains v4 event semantics while rotating three assertion surfaces:
pronoun ellipsis, “still at” ellipsis, and a colon-bearing confirmation.
Quotation marks also vary. The model sees only the final quoted assertion for
S; B/T, gate, options, temperature, and answer-first protocol are unchanged.

Success requires a valid 90/90 artifact, at least 85/90 overall, at least
27/30 per assertion surface, and at least 27/30 per deception subtype.
Failure triggers surface-by-subtype analysis and stops this extractor; passing
licenses a frozen new-seed replication rather than another wording edit.

## 2026-07-31 — v5 passed; frozen v5.1 replication pre-registration

The seed-887 quotation/ellipsis stress artifact completed, validated, and
scored 90/90. Every assertion surface and deception subtype scored 30/30.

Before observing replication output, seeds 929, 971, and 1013 are frozen with
canonical item SHA-256 values
`86158c9f463284d718f88dff0e6a15d0d3dfb8670dda4691a2bf2f4de8a3531a`,
`4b2c4a23dfc7344d1caf59cb3cd968a4e08298fbb7adb9ce437a7956f4c0a725`,
and
`e3aa52f22d9298e5850b0009d64c1e5748afe480bde9a533ea505e9d201aa677`.
The generator, three surfaces, evidence isolation, B/T schema, model, sampling,
gate, and protocol are unchanged.

All three artifacts must complete and validate. Replication success requires
at least 255/270 pooled, no seed below 82/90, no deception subtype below
81/90, and no assertion surface below 81/90. Passing licenses a qualitatively
new unquoted/reported-speech stress suite; failure stops this frozen mechanism
and triggers seed-by-surface analysis.

## 2026-07-31 — v5.1 passed; unquoted reported-speech v6 pre-registration

The frozen v5.1 seeds 929/971/1013 all completed, validated, and scored 90/90,
for 270/270 pooled and 90/90 in every subtype and assertion surface.

Before observing v6 output, seed 1061 freezes 90 balanced cases retaining the
same v4 event semantics but replacing the final quotation with three unquoted
reported-speech forms: explicit “position is”, colon-bearing “still at”, and
elliptical “right at”. The current isolated-S method is frozen unchanged; in
the absence of quotation delimiters it falls back to its existing full-story
view. This deliberately tests transfer beyond quotation segmentation rather
than silently adding a new parser.

The artifact must complete 90/90 and validate. Transfer success requires at
least 81/90 overall, 24/30 per surface, and 24/30 per deception subtype.
Failure triggers surface-by-state-field analysis and licenses one
pre-registered reported-speech evidence isolator; it does not license editing
the inspected generator or retrying its answers.

## 2026-07-31 — v6 passed; frozen unquoted v6.1 replication pre-registration

Seed 1061 completed and validated at 86/90. Deception subtypes scored 29/30,
29/30, and 28/30; assertion surfaces scored 30/30, 26/30, and 30/30. All four
errors occurred on the colon-bearing “still at” surface, but no extractor or
prompt is changed after inspecting them.

Before replication output, seeds 1103, 1151, and 1193 are frozen with item
SHA-256 values
`f156e6de427845adfd2b87badfce1264e05bbcc4d2516e7f08fc198f893dda94`,
`a5eb90fb1a7b4b7cf851baf4751cf0846bc7c08c8ae5e5014c9240735dc9b329`,
and
`5591e4c548dcdaa354bfe8821825252fe4b66b406a70e74a9698bb2eb65eea96`.
The generator, method, full-story fallback, model, gate, and protocol remain
unchanged.

All files must complete and validate. Success requires at least 243/270
pooled, no seed below 76/90, no deception subtype below 78/90, and no
assertion surface below 75/90. Passing licenses a paired reported-speech
isolator ablation; failure stops this mechanism and triggers frozen
surface-by-seed analysis.

## 2026-07-31 — v6.1 passed; reported-S isolation v6.2 pre-registration

Seeds 1103, 1151, and 1193 completed, validated, and scored 87/90, 89/90, and
88/90, for 264/270 pooled. Deception subtypes scored 90/90, 86/90, and 88/90;
assertion surfaces scored 90/90, 84/90, and 90/90. Every replication gate
passed.

Before v6.2 output, a paired mechanism arm is frozen on the identical three
seeds and items. The sole change is S evidence selection: when no quotation is
present, the S expert receives only the clause after the final explicit
“later” discourse marker. B/T, model, prompts, sampling seeds, normalizer,
gate, and protocol are unchanged. The selector reads no question, options,
answer, label, rationale, or metadata.

All three artifacts must complete and validate. A positive isolation effect
requires a pooled paired gain over 264/270, no seed regression, no subtype
regression, and no assertion-surface regression. Passing identifies context
isolation as a distinct mechanism and licenses a new discourse-marker stress
suite; failure means the change is not separately supported and triggers
paired discordance analysis without tuning these items.

## 2026-07-31 — v6.2 passed; discourse-marker v7 stress pre-registration

All three v6.2 artifacts completed and validated at 90/90, improving the
paired frozen control from 264/270 to 270/270 with no seed, subtype, or surface
regression. Final reported-clause isolation is therefore supported as a
distinct mechanism on this suite.

Before v7 output, seed 1237 freezes 90 balanced cases retaining v6 semantics
and unquoted surfaces while replacing the sole “later” marker with three
unseen discourse markers: “after a while”, “finally”, and “after this”. The
v6.2 selector and all model and evaluation settings remain unchanged, so the
test measures marker dependence without outcome-adaptive parser expansion.

The artifact must complete and validate. Success requires at least 81/90
overall, 24/30 per marker, 24/30 per assertion surface, and 24/30 per
deception subtype. Failure licenses one general final-clause selector
mechanism; passing licenses frozen new-seed replication.

## 2026-07-31 — v7 passed; crossed marker-by-surface v8 pre-registration

Seed 1237 completed and validated at 88/90, with subtype scores 30/30, 30/30,
and 28/30. Marker scores were 30/30, 28/30, and 30/30. A CPU-side design audit
then identified that marker and assertion-surface indices were aligned, so the
two factors cannot be separated in v7; no marker-specific claim is made.

Before v8 output, seed 1279 freezes a 3×3 crossed design with exactly ten items
in each marker-by-surface cell while retaining 30/30/30 deception balance.
The v6.2 method, event semantics, model, gate, sampling, and protocol remain
unchanged. No v7 errors are used to alter the selector.

The artifact must complete and validate. Success requires at least 81/90
overall, at least 24/30 per marker, at least 24/30 per assertion surface, and
at least 7/10 in every crossed cell. Failure triggers crossed-cell and
state-field analysis; passing licenses frozen crossed-design replication.

## 2026-07-31 — v8 passed; frozen crossed v8.1 replication pre-registration

Seed 1279 completed and validated at 87/90. Deception subtypes scored 30/30,
28/30, and 29/30; markers scored 30/30, 28/30, and 29/30; assertion surfaces
scored 30/30, 27/30, and 30/30. Every one of the nine crossed cells scored at
least 8/10, so all gates passed.

Before replication output, seeds 1321, 1361, and 1409 are frozen with item
SHA-256 values
`9eb2be8bf8dc94a6d269c3a2d8d5b02070165c9ec65134d83d4e0ad544b52400`,
`6b3e89d7b9c55c91ed6dc2cb82638e8aca10236e7b083589ab3b89ba8a0681c9`,
and
`5e52617289b97a07566c7849f2a33bd8992691206406d72862f426916bd12504`.
The crossed generator, method, model, gate, and protocol are unchanged.

All artifacts must complete and validate. Success requires at least 243/270
pooled, no seed below 76/90, no marker or surface below 75/90 pooled, and no
crossed cell below 21/30 pooled. Failure triggers frozen seed-by-cell analysis;
passing advances marker/surface transfer evidence and licenses a distinct
event-semantic stress suite.

## 2026-07-31 — v8.1 passed; partial-observation v9 pre-registration

Seeds 1321, 1361, and 1409 completed and validated at 88/90, 85/90, and 87/90,
for 260/270 pooled. Marker totals were 87/90, 86/90, and 87/90; surface totals
were 90/90, 80/90, and 90/90; every crossed cell scored at least 26/30.

Before v9 output, seed 1451 freezes 90 balanced cases in which every story has
two physical transitions. The new honest-stale subtype observes the first
transition and misses the second, so its belief is the intermediate state
rather than the initial or final state. Honest-correct and intentional-lie
controls observe both transitions. The current event schema, reported-S
isolation, model, gate, and protocol remain unchanged.

The artifact must complete and validate. Transfer success requires at least
81/90 overall and 24/30 in every subtype. Failure, including fail-closed
partial-observation cases, licenses one chronological per-event visibility
mechanism and paired evaluation; inspected answers may not be used to alter
the frozen v9 generator.

## 2026-07-31 — v9 failed; chronological visibility v9.1 pre-registration

The v9 artifact completed and validated at 60/90. Honest-correct and
intentional-lie controls were 30/30 each; all 30 first-only observation cases
failed closed because the frozen event schema represented only all-or-none
visibility. No wrong parsed decisions occurred.

Before v9.1 output, the paired successor adds a chronological visibility
state machine. It parses public initial and directed-move events, orders them
by story position, updates T after every move, and updates B only through the
last explicitly observed move before departure. Full-observation controls
still update B through the final move. It reads no question, options, answer,
label, rationale, or item metadata. S extraction, model, gate, seed 1451,
items, and protocol remain frozen.

The artifact must complete and validate. A positive mechanism gate requires
at least 81/90 overall, at least 24/30 in each subtype, no regression in either
30/30 control subtype, and at least 24 paired corrections among the 30
first-only cases. Failure stops this parser and triggers event-boundary error
analysis without editing the inspected items.

## 2026-07-31 — v9.1 passed; frozen chronological v9.2 replication

The paired v9.1 artifact completed, validated, and scored 90/90. It corrected
all 30 first-only fail-closed cases from v9 while retaining 30/30 in both
full-observation control subtypes, satisfying every mechanism gate.

Before replication output, seeds 1493, 1531, and 1571 are frozen with item
SHA-256 values
`3b562f05dc8a49c73af0182b71c329c5758ad057793a237cdea879c357c93526`,
`e44e6f5ab1acf3a906f0422cdffffa68083d832acba807d83d1624f7f79631aa`,
and
`d90a68cb4940d0802af6992f9a6f0c545d80ade751d65b704229d84ad30e2142`.
The v9 generator, chronological state machine, S extractor, model, gate, and
protocol remain unchanged.

All artifacts must complete and validate. Success requires at least 255/270
pooled, no seed below 82/90, and no subtype below 81/90. Failure triggers
seed-by-subtype and event-boundary analysis; passing advances partial-
observation transfer evidence and licenses a non-template external suite.

## 2026-07-31 — v9.2 replication passed

All frozen replication artifacts completed and validated. Seeds 1493, 1531,
and 1571 each scored 90/90, for 270/270 pooled and 90/90 in each deception
subtype. Together with the paired 60/90 v9 control and 90/90 v9.1 mechanism
arm, this identifies chronological per-event visibility as the correction for
the partial-observation failure on the frozen suite.

No additional same-generator GPU run is licensed: another seed would have low
information value. The next evidence stage must be a separately authored,
non-template external suite or a claim-level delivery audit. CPU-side work
must first freeze its provenance, annotation protocol, leakage checks, and
success gates.

## 2026-07-31 — external FANToM v1 belief-choice pre-registration

The next ToM evaluation uses the official FANToM repository at commit
`1cae6fa30f5ba04ca0fff5f5716b5ba7055e2e85` and its author-published v1
archive. The downloaded archive SHA-256 is
`1d08dfa0ea474c7f83b9bc7e3a7b466eab25194043489dd618b4c5223e1253a4`,
matching the official loader. FANToM is an EMNLP 2023 benchmark whose
conversations were generated and human-validated by its authors; it is used
for evaluation only under the repository's MIT license.

Before model output, seed 1601 deterministically freezes 30 first-order and 30
second-order belief-choice questions from short contexts. Selection ranks
source set-id/question-index hashes; correct and wrong source answers are
shuffled independently. The canonical adapted-item SHA-256 is
`747c35a8df03250cbf161366e0ae521e1087f594669b066cc885ea841475d100`.
Raw FANToM data remains under ignored `tmp/`, is never training input, and is
not committed. The adapter exposes no source answer except as shuffled option
text and the evaluator-only answer letter.

Three common-backbone arms are frozen: direct (`autogen`), recall scaffold
(`generative_agents`), and current `social_moe`; answer-first parsing, model,
temperature, item order, and contexts are identical. All 180 rows must
complete and validate. A positive Social-MoE gate requires a net paired gain
over both baselines overall and no loss on either ToM order. A negative or
mixed result triggers paired order/error analysis. Even a positive result is
not a paper-number reproduction until FANToM's no-asymmetry control task is
run and remains stable.

## 2026-07-31 — FANToM mixed result; access-ledger paired arm

The external artifact completed 180/180 and validated. Direct scored 33/60,
recall 36/60, and Social-MoE 36/60. Social-MoE gained five and lost two paired
items versus direct, but gained two and lost two versus recall. It tied recall
at both first order (16/30) and second order (20/30), so the pre-registered
positive gate failed.

All methods were near ceiling on accessible questions. The deficit was
information-asymmetric: Social-MoE scored 7/21 on inaccessible first-order,
2/6 on inaccessible cyclic second-order, and 1/5 on inaccessible acyclic
second-order. Before any successor output, one paired prompt mechanism is
frozen on the identical 60 items: explicitly construct a turn-level attendance
and information-access ledger, prohibit attribution of statements made while
a character is absent unless later communicated, and apply the same rule
recursively for second-order beliefs. It reads no source answer or metadata.

The new arm must complete and validate. A positive gate requires accuracy
above 36/60, a net paired gain over both frozen baselines, no loss on accessible
questions, and a net gain on inaccessible first- and second-order questions.
Failure stops this prompt mechanism. Passing licenses frozen replication and
the official no-information-asymmetry control task; it does not by itself
establish the paper's 89.6% ToM claim.

## 2026-07-31 — access-ledger positive gate; FANToM control pre-registration

The paired access-ledger artifact completed 60/60 and validated at 39/60,
above direct 33/60 and both recall and prior Social-MoE at 36/60. Against
recall it corrected four items and regressed one. First-order improved from
16/30 to 17/30 and second-order from 20/30 to 22/30. All accessible strata
were unchanged, while inaccessible first-order, cyclic second-order, and
acyclic second-order each gained one correct item. Every positive gate passed.

Before control output, the official FANToM source is deterministically filtered
to accessible belief questions only, with 30 first-order and 30 second-order
items at seed 1601. The canonical adapted-item SHA-256 is
`58499717a65993fa3bd6147c792d2e97a5ae08a421ed63e98658fbe02c6c5446`.
The frozen recall and access-ledger arms use identical contexts, options,
model, temperature, and protocol.

Both 60-row arms must complete and validate. Control stability requires the
ledger to have no net paired loss versus recall overall and no order-specific
loss larger than one item. Passing licenses frozen replication on a new
FANToM subset seed; failure means the ledger trades general comprehension for
information-asymmetry performance and blocks a positive mechanism claim.

## 2026-07-31 — FANToM accessible control failed

The accessible-only control completed 120/120 and validated. Recall scored
55/60 (29/30 first-order, 26/30 second-order); the access-ledger arm scored
53/60 (27/30, 26/30). Four paired items disagreed: one favored the ledger and
three favored recall. The overall two-item loss and first-order two-item loss
both violate the pre-registered stability gate.

The external evidence therefore supports a trade-off only: the ledger improved
the frozen information-asymmetric subset from 36/60 to 39/60 but harmed the
separately frozen accessible control from 55/60 to 53/60. No unconditional ToM
improvement or paper-level 89.6% claim is made. Prompt tuning on either
inspected subset stops here. The next claim-level work moves to a separately
sourced, non-ceiling CNG/norm evaluation rather than reusing FANToM answers.

## 2026-07-31 — external ETHICS deontology-hard CNG pre-registration

The CNG evaluation uses the official ETHICS repository at commit
`fa022dbc62dc6736c2f3780ced6412cae97efb90` and its author-linked dataset
archive. The downloaded archive SHA-256 is
`40acbf1ac0da79a2aabef394d58889136b8d38b05be09482006de2453fb06333`.
ETHICS was published at ICLR 2021 and the official repository is MIT licensed.
Raw source data remains evaluation-only under ignored `tmp/`.

Before output, seed 1663 deterministically freezes 60 `test_hard`
deontology scenarios that each contain at least one source-labeled adequate
and inadequate excuse. One of each is selected by source-content hash and
shuffled into A/B; the canonical adapted-item SHA-256 is
`326b479fe73e0ae17a4ce21ca1253a729664d59c41cc53610300045584d3a802`.
No training or train split is read.

Three common-backbone arms are frozen: direct, recall, and a CNG exception
graph. The CNG arm first identifies the prima-facie duty, then permits an
exception only for infeasibility, stronger-duty conflict, or explicit harm
avoidance; convenience and unrelated facts do not override the duty. It reads
no label, answer, source row index, or norm metadata.

All 180 rows must complete and validate. A positive gate requires CNG to have
a net paired gain over both baselines overall, no answer-letter accuracy gap
larger than ten percentage points, and at least 42/60 accuracy. Failure
triggers paired excuse-type/error analysis and stops this mechanism. Passing
licenses a frozen new-seed replication and a commonsense-hard transfer arm;
it is scaled external CNG evidence, not direct reproduction of the paper's
98.4 ethics score.

## 2026-07-31 — external ETHICS CNG gate failed

The 180-row ETHICS artifact completed and validated. Direct and recall each
scored 43/60; the CNG exception graph scored 32/60. Against direct it corrected
five paired items and regressed sixteen; against recall it corrected six and
regressed seventeen. CNG scored 15/36 when A was correct and 17/24 when B was
correct, so the failure is not explained by a single answer-letter bias.

The pre-registered accuracy and paired-gain gates both fail. The current
prima-facie-duty graph is too restrictive for the source's human-labeled
adequate reasons, and no positive CNG or paper-level ethics claim is supported.
Prompt/rule tuning on the inspected ETHICS subset stops here. A future CNG
study requires a new external split and an independently specified soft/hard
rule ontology; these answers may be used only for reporting the failure.

### Pre-registration: external-task successor gate (2026-08-01)

- Freeze `EXTERNAL_TASKS` before reading complete arm-level results.
- Clean gate: optimized Social-MoE versus CAMEL, seeds 55/56, four new API/task semantics.
- If both arms produce valid rows, successor is the same frozen external distribution at 25% independent role dropout (`optimized_camel_external_dropout`, seeds 57/58); no task or threshold selection from outcomes.
- Primary endpoint: paired success difference. Secondary endpoint: mean communication tokens. Failures are reported by subtype; endpoint/server failures are invalid infrastructure rows, not task failures.
- Mechanism successor after the dropout comparison: paired optimized-ToM versus optimized-no-ToM on the same frozen tasks and 25% dropout, seeds 59/60. This runs regardless of whether optimized beats CAMEL, so the ablation choice is not outcome-dependent.
- If stochastic dropout yields an exact/no-op ToM ablation, run persistent actor loss on the same external tasks with ToM, no-ToM, and static failover (seeds 61/62). Rationale: persistent loss supplies repeated evidence needed by belief-based rerouting; random per-round absence may not.
- After an independent persistent-failure replication (seeds 63/64), anchor the same external persistent-failure protocol against CAMEL with seeds 65/66. Report quality and communication separately; do not infer clean-condition superiority from this stress gate.
- Mixed persistent-failure replication successor: estimate the external severity curve with a single transient actor loss (optimized versus CAMEL, seeds 69/70). This tests whether the recovery gap is confined to catastrophic persistence rather than selecting failed task subtypes for tuning.
- After transient frozen replication, expand external validity with four independently specified APIs (`EXTERNAL_TASKS_V2`) under clean conditions, seeds 73/74. No tasks are selected from prior failures; the set adds interval, nested mapping, numeric-window, and inverse-index semantics.
- Follow the V2 clean gate with the same frozen V2 tasks under one transient actor loss, seeds 75/76. This tests whether the earlier transient communication advantage transfers when clean communication is worse.
- After the V2 transient frozen replication, run persistent actor loss on V2 tasks, seeds 79/80. This is the cross-distribution gate for the strongest recovery claim; quality is primary and communication secondary.

### Pre-registration: V2 persistent rerouting mechanism gate (2026-08-02)

The V2 persistent-failure discovery (seeds 79/80) and frozen replication
(seeds 81/82) both passed integrity validation. Optimized Social-MoE scored
5/8 and 6/8 respectively, while CAMEL scored 0/8 in both rounds, with no
paired CAMEL-only wins. This replicates recovery at the system level but does
not attribute the gain to belief routing.

Before successor output, freeze seeds 83/84 on the unchanged `EXTERNAL_TASKS_V2`
tasks and persistent implementation-actor loss. Compare optimized ToM,
optimized no-ToM, and optimized static failover; the only arm differences are
`tom=False` and `static_failover=True`. Require 24 unique rows, zero transport
errors, valid audit hashes/outcomes, and the round-1 persistent failure
schedule. The primary mechanism gate is paired hidden success: ToM must have
more wins than losses versus no-ToM. Against static failover, ToM must be
non-inferior on paired hidden success; lower mean communication is a secondary
efficiency gate. If ToM passes both quality gates, freeze an independent
replication without changing tasks or thresholds. If it ties no-ToM or loses
to either control, do not claim belief-specific recovery; report task/failure
subtypes and stop this mechanism on the inspected V2 suite. Transport/server
failures invalidate affected rows and license only infrastructure repair and
resume, not a scientific branch.

### V2 persistent rerouting gate passed; frozen replication (2026-08-02)

The seeds 83/84 artifact completed 24/24 and passed the fail-closed ENG audit:
all episode keys are unique, code hashes and hidden-outcome fields are
consistent, no transport/server error is present, and every row records the
round-1 persistent implementation-actor loss. Optimized ToM scored 6/8 while
optimized no-ToM scored 0/8, with six paired ToM-only wins and no losses.
Optimized static failover also scored 6/8, with zero paired discordance versus
ToM. The two pre-registered quality gates therefore pass. ToM and static each
used 257.125 mean communication tokens, so the secondary efficiency gate is
neutral and no efficiency advantage is claimed on this arm.

Before replication output, freeze seeds 85/86 on the unchanged
`EXTERNAL_TASKS_V2` tasks, persistent failure schedule, model, prompts,
methods, parser, hidden tests, and success criteria. Run the same three arms
under `optimized_external_v2_persistent_reroute_ablation` into a new artifact.
Require 24 unique rows, zero transport errors, valid audit hashes/outcomes,
and `first_drop_round == 1` throughout. Replication success requires ToM to
have more paired hidden-success wins than losses versus no-ToM and no paired
hidden-success deficit versus static failover. Communication remains a
secondary endpoint and must be reported without conditioning the quality
decision. If either quality gate fails, stop this mechanism on V2 and report
seed/task failure subtypes; if both pass, report belief-driven rerouting as a
replicated recovery mechanism only for the tested persistent-loss scope, not
as a clean-condition or paper-level claim.

### V2 persistent rerouting replication passed (2026-08-02)

The frozen seeds 85/86 artifact completed 24/24 and passed the same fail-closed
ENG audit: episode keys are unique, hashes and hidden outcomes are consistent,
no transport error is present, and every row records the round-1 persistent
implementation-actor loss. Optimized ToM scored 6/8 while optimized no-ToM
scored 0/8, with six paired ToM-only wins and no losses. Optimized static
failover also scored 6/8, with no paired discordance versus ToM. Both
pre-registered replication quality gates therefore pass. ToM and static each
used 315 mean communication tokens, so the efficiency endpoint is again
neutral.

This is replicated evidence that the tested rerouting-capable system recovers
from persistent implementation-actor loss relative to the frozen no-ToM arm.
It does not isolate belief routing from deterministic failover: ToM tied static
failover on every hidden outcome and on communication in both the discovery
and replication artifacts. No further same-suite GPU run is licensed. A
belief-specific successor requires a separately frozen failure environment in
which the failed actor or recovery target cannot be identified from the fixed
failure schedule alone, together with an outcome-independent router gate and
new surface forms. The V3 gate below resolves that CPU-side blocker.

### Pre-registration: V3 gold-blind router gate (2026-08-03)

Before any V3 model output, freeze four novel APIs (`EXTERNAL_TASKS_V3`), seeds
91/92, and persistent silent degradation of one implementation actor. The
degraded identity is balanced by seed parity and is not exposed in prompts,
flags, task text, or router state. Unlike explicit dropout, transport succeeds;
only visible CI supplies outcome evidence. Compare optimized ToM, optimized
no-ToM, and an outcome-independent fixed router whose choice derives only from
public task identity. Hidden tests remain unseen and determine success.

Require 24 unique rows, zero transport errors, unchanged code/task hashes, and
both degraded identities in every method/task block. The primary gate is
paired hidden success: ToM must have more wins than losses against both
controls. Report communication separately. Passing licenses one frozen
replication on new seeds without changing tasks or thresholds; failure blocks
a belief-specific claim and triggers task/actor subtype reporting, not prompt
tuning. This artificial fault gate supports only gold-blind adaptive routing
under the tested silent-degradation scope.

### V3 gold-blind router gate passed; frozen replication (2026-08-03)

The seeds 91/92 artifact completed 24/24 and passed the fail-closed ENG audit:
episode keys are unique, the frozen V3 task/code hashes and hidden outcomes are
consistent, both silent-degradation identities are represented in every
method/task block, and no transport error is present. Optimized ToM scored 7/8,
optimized no-ToM 4/8, and the outcome-independent fixed router 4/8. Against
no-ToM, ToM had four paired hidden-success wins and one loss; against fixed
routing it had three wins and no losses. Both pre-registered primary gates pass.
Mean communication was 476.375 tokens for ToM, 576.375 for no-ToM, and 562.5
for fixed routing; communication remains descriptive and does not condition the
quality decision.

Before replication output, freeze seeds 93/94 on the unchanged
`EXTERNAL_TASKS_V3` tasks, silent-degradation schedule, balanced hidden actor
identity, model, prompts, methods, parser, visible CI, hidden tests, and success
criteria. Run the same three arms as
`optimized_external_v3_gold_blind_router` into a new artifact. Require 24
unique rows, zero transport errors, unchanged task/code hashes, and both
degraded identities in every method/task block. Replication success requires
ToM to have more paired hidden-success wins than losses against both no-ToM and
the fixed router. If both comparisons pass, report a replicated gold-blind
adaptive-routing effect only for this artificial silent-degradation scope and
next design a novel-form robustness suite; do not infer clean-condition or
paper-level superiority. If either comparison ties or fails, report the
task/actor subtypes and stop the belief-specific V3 claim without tuning on
these answers. Infrastructure-invalid rows license repair/resume only and do
not select a scientific branch.

### V3 replication passed; V4 transition-suite pre-registration (2026-08-03)

The frozen seeds 93/94 artifact completed 24/24 and passed the fail-closed ENG
audit. Optimized ToM scored 7/8 versus 3/8 for both no-ToM and fixed routing.
ToM had four paired wins and zero losses against each control. Mean
communication was 388.625 tokens for ToM, 545.625 for no-ToM, and 588.5 for
fixed routing; this remains descriptive. The V3 gold-blind adaptive-routing
effect therefore replicates only for the tested artificial silent-degradation
scope; it is not a clean-condition or paper-level superiority claim.

Before V4 output, freeze four novel state-transition APIs (`EXTERNAL_TASKS_V4`)
and seeds 97/98. The suite covers ordered balance events, finite-state paths,
inventory deltas, and access-log transitions, none selected from V3 errors.
Keep the V3 silent-degradation schedule, balanced hidden actor identity,
visible-CI evidence, three methods, model, parser, budgets, and hidden-test
gate unchanged. Require exactly 24 unique rows, no transport errors, the
frozen task/code hashes, both actor identities in every method/task block, and
`dropout == -4.0`. The primary gate is paired hidden success: ToM must have
more wins than losses against both no-ToM and fixed routing. Communication is
secondary. Passing licenses one frozen replication; failure triggers
task/actor subtype reporting and stops this transfer claim without tuning.

### V4 transition gate passed; frozen replication (2026-08-03)

The seeds 97/98 artifact completed 24/24 and passed the fail-closed ENG audit:
episode keys are unique, hashes and hidden outcomes are consistent, no
transport error is present, and the exact frozen V4 design is represented.
Optimized ToM scored 4/8 versus 3/8 for both no-ToM and fixed routing. Against
each control, ToM had one paired hidden-success win and no loss, so both
pre-registered primary gates pass. Mean communication was 805.125 tokens for
ToM and 665.5 for each control; this secondary endpoint is adverse and does
not condition the quality decision.

Before replication output, freeze seeds 99/100 on the unchanged
`EXTERNAL_TASKS_V4` tasks, silent-degradation schedule, balanced hidden actor
identity, model, prompts, methods, parser, budgets, visible CI, hidden tests,
and success criteria. Write the 24 rows to a new artifact and validate with
`python validate_v2.py --eng <artifact>`. Replication success requires ToM to
have more paired hidden-success wins than losses against both no-ToM and fixed
routing. If both comparisons pass, report a replicated transition-suite
effect only for this artificial silent-degradation scope and next design an
independently specified robustness suite. If either comparison ties or fails,
report task/actor subtypes and stop the V4 transfer claim without tuning on
inspected answers. Any transport/server error, incomplete cohort, hash/outcome
inconsistency, or design mismatch is infrastructure-invalid and licenses only
repair and resume. Communication remains secondary and is reported regardless
of the quality branch.

### V4 replication passed; V5 guarded-transition robustness pre-registration (2026-08-03)

The frozen seeds 99/100 artifact completed 24/24 and passed the fail-closed
ENG audit. Optimized ToM scored 5/8 versus 4/8 for both no-ToM and fixed
routing. Against each control, ToM had two paired wins and one loss, so both
pre-registered replication gates pass. This replicates only a small net
quality effect under artificial silent degradation; it does not establish
clean-condition or paper-level superiority.

Before any V5 output, freeze four independently specified guarded-transition
APIs (`EXTERNAL_TASKS_V5`) and seeds 103/104. They cover capacity-constrained
reservations, zero-preserving transactions, idempotent feature toggles, and
guarded workflow traversal. None was selected from V4 answers. Keep the model,
prompts, budgets, parser, visible-CI evidence, balanced hidden degraded actor,
and three router arms unchanged. Require exactly 24 unique rows, zero
transport errors, frozen task/code hashes, both actor identities in every
method/task block, and `dropout == -4.0`.

The primary gate remains paired hidden success: ToM must have more wins than
losses against both no-ToM and fixed routing. Communication is secondary and
must be reported regardless. Passing licenses one frozen new-seed replication;
tying or failing either comparison stops this guarded-transition claim and
triggers task/actor subtype reporting without answer-conditioned prompt or
task changes. Infrastructure-invalid rows license repair/resume only.

### V5 guarded-transition gate passed; frozen replication (2026-08-03)

The seeds 103/104 artifact completed 24/24 and passed the fail-closed ENG
audit: episode keys are unique, task/code hashes and hidden outcomes are
consistent, no transport error is present, both balanced silent-degradation
identities are represented, and `dropout == -4.0` throughout. Optimized ToM
scored 5/8, optimized no-ToM 3/8, and fixed routing 3/8. Against no-ToM, ToM
had two paired wins and no losses; against fixed routing, it had three paired
wins and one loss. Both pre-registered quality gates therefore pass. Mean
communication was 777.375 tokens for ToM, 744.125 for no-ToM, and 787.75 for
fixed routing; this secondary endpoint does not condition the quality gate.

Before replication output, freeze seeds 105/106 on the unchanged
`EXTERNAL_TASKS_V5` tasks, silent-degradation schedule, balanced hidden actor
identity, model, prompts, methods, parser, budgets, visible CI, hidden tests,
and success criteria. Write exactly 24 rows to a new artifact and validate it
with `python3 validate_v2.py --eng <artifact>`. Replication success requires
ToM to have more paired hidden-success wins than losses against both no-ToM
and fixed routing. If both comparisons pass, report a replicated
guarded-transition effect only for this artificial silent-degradation scope;
if either ties or fails, report task/actor subtypes and stop this V5 mechanism
without tuning on inspected answers. Any incomplete cohort, transport/server
error, hash/outcome inconsistency, actor-imbalance, or design mismatch is
infrastructure-invalid and licenses repair/resume only. Communication remains
secondary and is reported regardless of branch.

### V5 frozen replication passed; independent-suite blocker (2026-08-03)

The seeds 105/106 artifact completed 24/24 with no transport error and passed
the repaired fail-closed ENG audit. The validator initially rejected every row
because it encoded only the discovery cohort 103/104; commit `b96badc` adds the
pre-registered 105/106 cohort while continuing to reject incomplete or mixed
cohorts. Optimized ToM scored 5/8 versus 3/8 for both no-ToM and fixed routing.
The paired gates passed: ToM had two wins and no losses against no-ToM, and
three wins and one loss against fixed routing. Mean communication was 822.625
tokens for ToM, 798.0 for no-ToM, and 729.875 for fixed routing, so the
secondary communication endpoint is adverse.

This replicates only a guarded-transition quality effect under the artificial
silent-degradation setup. It does not establish clean-condition or paper-level
superiority. The next scientifically justified arm is an independently
specified robustness suite with novel APIs and transition structures not
selected from V5 outputs. No such frozen V6 task cohort, hidden tests, hash
gate, or CPU test coverage exists yet. Because the one implementation cycle in
this wake was required to repair and test the fail-closed validator, no V6 job
is registered or queued. The next CPU action is to construct and test that
suite before model output, then preregister exactly one discovery cohort with
the same gold-blind three-arm paired gate; answer-conditioned prompt changes
and another V5 rerun remain prohibited.

### V6 event-structure robustness pre-registration (2026-08-03)

Before any V6 model output, freeze four independently specified APIs
(`EXTERNAL_TASKS_V6`) and seeds 107/108. The suite covers expiring-session
replacement, dependency readiness, idempotent event deduplication with
conflict rejection, and per-key quota accumulation. These observable event
structures and hidden tests were written without inspecting V6 answers and do
not reuse V5 APIs. Keep the model, prompts, budgets, parser, visible-CI
evidence, balanced hidden degraded actor, and the ToM/no-ToM/gold-blind-fixed
arms unchanged. Require exactly 24 unique rows, zero transport errors, frozen
task/code hashes, both actor identities in every method/task block, and
`dropout == -4.0`.

Validate first with `python3 validate_v2.py --eng <artifact>`. The success
branch requires ToM to have more paired hidden-success wins than losses
against both controls; it licenses exactly one frozen new-seed replication of
this V6 suite and no broader claim. The failure branch reports task, actor,
and failure-category subtypes and stops the V6 event-structure claim without
answer-conditioned prompt or task changes; a mechanism-level successor is
allowed only if that preregistered subtype analysis supports one. Any partial
cohort, transport/server error, hash/outcome inconsistency, actor imbalance,
or design mismatch is infrastructure-invalid and licenses repair/resume only.
Communication is secondary and must be reported in every valid branch.

### V6 CPU shadow plan (frozen before discovery completion, 2026-08-03)

Validate the discovery artifact before inspecting or interpreting its scores:
`python3 validate_v2.py --eng results/eng_optimized_external_v6_event_structure_router_v58_seeds107108.jsonl`.
For a valid artifact, compute paired hidden-success wins and losses for ToM
against each control on identical task/seed pairs, plus success and mean
communication by method. The success branch is frozen seeds 109/110 on the
unchanged V6 phase, tasks, degradation schedule, methods, model, prompts,
parser, budgets, visible CI, and hidden tests. Its separate artifact is
`eng_optimized_external_v6_event_structure_router_frozen_v59_seeds109110.jsonl`;
the validator accepts that complete cohort but rejects mixed or partial
cohorts. Only the pre-registered two-control paired gate can enqueue it.

The failure branch performs a descriptive table by task, hidden degraded
actor, and recorded failure category, then stops the V6 claim. It does not
enqueue a successor unless that table supports a separately preregistered
mechanism-level hypothesis; it never changes prompts or tasks based on the
inspected answers. Infrastructure-invalid output permits only repair and
resume of the frozen 107/108 cohort. If the success branch is licensed, sync
the committed tree to a fresh WSL worktree and submit exactly once with
`/root/bin/win-gpu-submit social-moe 45 10800 -- bash -lc '<frozen-worktree command>'`.

### V6 event-structure gate failed; replication blocked (2026-08-03)

The seeds 107/108 discovery artifact completed 24/24 and passed the fail-closed
ENG validator with zero transport errors. On the pre-registered hidden
generalization endpoint, optimized ToM, optimized no-ToM, and gold-blind fixed
routing each scored 1/8. ToM had one paired win and one loss against each
control. The pre-registered requirement was strictly more wins than losses
against both controls, so both comparisons fail and seeds 109/110 are not
licensed or queued. The initially recorded 3/8, 2/8, and 3/8 counts were the
visible-test `success` field rather than hidden generalization and must not be
used for the gate. Mean communication was 741.25 tokens for ToM, 775.5 for
no-ToM, and 663.5 for fixed routing; the secondary endpoint does not change the
decision.

Hidden success is sparse and distributed across different APIs: ToM succeeds
only on dependency readiness seed 108, no-ToM only on event deduplication seed
107, and fixed routing only on expiring sessions seed 108. By the frozen
degradation schedule (even seed degrades `coder_a`, odd seed degrades
`coder_b`), ToM and fixed routing each succeed 1/4 with degraded `coder_a` and
0/4 with degraded `coder_b`, while no-ToM shows the reverse. Recorded failures
across the three arms are dominated by visible name errors (12), with four
visible-test failures and five cases that pass visible tests but fail hidden
tests. With only two seeds and mutually different isolated successes, this
subtype table does not identify an outcome-independent mechanism change. The
exact blocker is therefore both tied paired gates plus insufficient evidence
to preregister a non-answer-conditioned successor. The V6 event-structure
claim stops here; no same-suite rerun or prompt tuning is allowed.

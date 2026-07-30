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

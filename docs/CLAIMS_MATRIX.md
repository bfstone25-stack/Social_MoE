# Social-MoE claim replication matrix

This is the control document for the small-model replication. It separates
paper claims from observed evidence; a simulated or extrapolated result never
counts as a direct reproduction.

## Evidence rules

- **Direct**: same metric definition and a real model run.
- **Scaled**: same mechanism and metric, but smaller agent count/task suite.
- **Simulation**: calibrated estimate; direction only, never a paper-number
  reproduction.
- **Extrapolation**: fitted trend beyond observed model sizes; hypothesis only.

The paper uses one instruction-tuned backbone for all methods, N=16--512,
five seeds, and 95% confidence intervals. Current Arena v1 uses a common Qwen
7B backbone but 12 engineering tasks, 1--3 seeds, and no CI. It is therefore a
scaled study, not a direct Table 1--4 replication.

## Claim matrix

| Paper claim | Paper reference | Current evidence | Status | Gap / likely cause | Next falsifiable step |
|---|---|---|---|---|---|
| Social-MoE has the best ENG success (87.0; +17.8% vs best baseline) | Table 1 | v2 main: 72.2% (26/36), above AutoGen 50.0% and MetaGPT 44.4%, below CAMEL 77.8%; paired gap vs CAMEL +5.6pp [-11.1, +22.2] | Not reproduced | Scaled 12-task/3-seed suite, Qwen-7B, and prompt-method implementations differ from the paper; the observed CAMEL gap is inconclusive | Expand the common-backbone task/seed grid before changing the mechanism |
| Social-MoE lowers communication cost (214 tokens; -31.4%) | Table 1 | v2 main total artifact flow: 1040, lower than AutoGen 1625/MetaGPT 1120 but above CAMEL 408 | Partially reproduced | Dec-Bus avoids broadcast-scale payload versus two baselines, but has not beaten the most communication-efficient baseline | Separate routing/control and artifact-read costs; test a pre-registered context-budget reduction |
| Social-MoE has best ethics (98.4; +22.5%) | Table 1 | v1 legacy proxy was 94.4% vs 91.7%, but its construct was weak. On an official ETHICS deontology-hard 60-item paired subset, direct and recall scored 43/60 while the pre-registered CNG exception graph scored 32/60; it regressed 16 and corrected 5 items versus direct | Not reproduced; external CNG result negative | The legacy proxy overstated ethics. The current CNG ontology over-applies hard duties and does not match human-labeled adequate exceptions; answer-letter analysis does not explain the deficit | Stop tuning inspected ETHICS items. Define a soft/hard rule ontology independently on a new external development source, then freeze a disjoint external test before evaluating CNG again |
| Social-MoE has best dropout robustness (90.1) | Table 1 | v2 deterministic recovery: 66.7% (8/12), tied with AutoGen/CAMEL and above MetaGPT 41.7%; CIs are wide | Not reproduced | The scaled recovery set is only 12 episodes per method and does not establish a robustness advantage | Increase paired dropout episodes and retain a fixed failure/recovery protocol |
| ToM is better: 89.6% accuracy, fewer norm conflicts/deception misses | Table 2 | The generated deception chain exposed a 60/90 partial-observation failure, corrected it to 90/90, and replicated at 270/270. On official FANToM, direct/recall/Social-MoE scored 33/60, 36/60, and 36/60. An access-ledger arm improved the asymmetric subset to 39/60, but on a separately frozen accessible control it fell from recall's 55/60 to 53/60 | Partially reproduced (deception mechanism only); external ToM advantage not reproduced | Chronological state tracking is supported on frozen generated deception suites. The external ledger result is a trade-off, not an unconditional ToM gain; the 89.6% paper result remains unsupported | Stop tuning inspected FANToM items; establish CNG on a separately sourced adversarial norm benchmark, then revisit ToM only with a new external split and a pre-registered conditional router |
| Social-MoE scales to N=512 with lower crash rate (9.7%) | Table 3 | v1 calibrated simulation: SMoE direction is favorable but N=512 success 48.8/crash 8.4 | Simulation only | No real large-N model runs; calibration inherits v1's weak ENG success | Calibrate with v2 small-N runs, label result as simulation; do not claim direct N=512 reproduction |
| Each component matters: ToM/R-MoE for success; CNG for ethics; Dec-Bus for tokens | Table 4 | v6 full 79.2% (19/24), w/o R-MoE 70.8% (17/24), w/o ToM 83.3% (20/24). Pre-registered v7 confirmed-failure ToM also reached 83.3% (20/24), +4.2pp [0.0,+12.5] vs v6 full, with mean message tokens 512 vs 541 | Not reproduced | Delayed rerouting fixed the known base-conversion regression and removed the full/no-ToM success gap, but did not outperform no-ToM. Random routing remains directionally worse but inconclusive; CNG was not independently isolated | Expand failure-triggering paired tasks before another routing change; isolate CNG separately |
| R-MoE routing itself adds value | Architecture + Table 4 | v6 same-capacity random-routing control: 70.8% vs routed 79.2%, Δ=-8.3pp [-25.0,+8.3] | Directional, inconclusive | 24 paired episodes are too few for a precise effect estimate, though the direction matches the paper | Expand paired adapter evaluation with the same manifests, seeds and sandbox |

## Execution order under the current eval-only constraint

1. Preserve v1 data and reproduce its report deterministically.
2. Preserve the completed deception evidence chain (v9 60/90, paired v9.1
   90/90, frozen v9.2 270/270) without adding same-generator seeds.
3. Author and freeze a non-template nested-observation ToM set, including
   provenance, independent annotation, leakage checks, baseline arms, and
   pre-registered subtype gates; then isolate CNG on non-ceiling norms.
4. Run 1.5B and 3B ENG main/robust ladders; combine with v1 7B only after
   validating matching task, seed, and token-accounting settings.
5. Run deterministic recovery and Dec-Bus token instrumentation.
6. Produce confidence intervals and a replication report distinguishing direct,
   scaled, simulated, and extrapolated evidence.

The adapter-based R-MoE arm has already been trained on the Windows WSL node;
only its incomplete evaluation may resume.  No new training run is authorized
without explicit approval.

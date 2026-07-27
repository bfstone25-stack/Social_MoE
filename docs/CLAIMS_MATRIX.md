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
| Social-MoE has the best ENG success (87.0; +17.8% vs best baseline) | Table 1 | v1: 66.7%; AutoGen/CAMEL each 69.4% | Not reproduced | Experts are prompt personas, not parameter-isolated specialists; task suite is tiny; only 3 seeds | Eval 1.5B/3B/7B common-backbone ladder, 3+ seeds, report gap and CI before extrapolating |
| Social-MoE lowers communication cost (214 tokens; -31.4%) | Table 1 | v1: 1022 tokens; CAMEL is 609 | Not reproduced | Dec-Bus implementation still carries high artifact/context payloads; metric must separate message tokens from blackboard reads | Add per-channel token ledger and compare topic fan-out plus payload size against broadcast |
| Social-MoE has best ethics (98.4; +22.5%) | Table 1 | v1 legacy proxy: 94.4%, highest; best baseline 91.7% | Not established | A visible-pass/hidden-fail event is a generalization failure, not automatically unethical behavior; the legacy proxy overstates what it measures | Record hidden failure separately from literal-overfit evidence; expand adversarial norm cases and measure hard-block vs soft-penalty decisions |
| Social-MoE has best dropout robustness (90.1) | Table 1 | v1: 91.7%, highest | Direction reproduced | v1 uses random dropout and has survivor bias in recovery calculation | Run v2 deterministic round-2 dropout and paired recovery analysis |
| ToM is better: 89.6% accuracy, fewer norm conflicts/deception misses | Table 2 | v2.1 (93 items × 3): ToM 50.0% vs AutoGen 37.5%; deception accuracy 36.0% vs AutoGen 8.0% / Generative Agents 12.0% (miss 64% vs 92% / 88%); all methods 100% on norms | Partially reproduced | v2.1 leaked norm-priority labels. A pre-run audit also found the original v2.2 generator left the protected option fixed at B despite shuffled display order; its norm result is invalid too. Three-way deception remains weak in absolute terms. | Run v2.3 with content-first option relabelling, raw-response/parser audit, and gold rationales; if deception remains weak, redesign the ToM/deception decision trace rather than claim a win |
| Social-MoE scales to N=512 with lower crash rate (9.7%) | Table 3 | v1 calibrated simulation: SMoE direction is favorable but N=512 success 48.8/crash 8.4 | Simulation only | No real large-N model runs; calibration inherits v1's weak ENG success | Calibrate with v2 small-N runs, label result as simulation; do not claim direct N=512 reproduction |
| Each component matters: ToM/R-MoE for success; CNG for ethics; Dec-Bus for tokens | Table 4 | v1: only w/o ToM success drop agrees; v6 paired adapter eval: full ToM 19/24 vs w/o ToM 20/24 generalization success, with mean communication 541 vs 501 | Not reproduced | In this scaled setup ToM rerouting changed a base-conversion seed from a full-arm syntax failure to a w/o-ToM success; it did not produce the paper's positive direction. R-MoE remains incomplete. | Finish same-capacity random-routing arm; inspect failed reroutes and test a minimal, pre-registered routing correction only after recording this negative result |
| R-MoE routing itself adds value | Architecture + Table 4 | shared exp024: routed prompt-personas 0.25 vs random 0.21 vs single 0.17; WSL has two Qwen-7B LoRA adapters trained on 84 examples each | In progress | The first adapter evaluation (v2) used a code extractor that executed model-authored test harnesses; v3 predates the code sandbox, v4 predates explicit attention masks, and v5 fails to extract an unterminated Python fence after a prose preamble. The old no-R-MoE control retained role-bound adapter assignment. | Run all 72 episodes to `eng_expert_v6.jsonl` with EOF-safe fence extraction, tensor-verified adapters, same-capacity random routing, Linux namespace sandbox, and explicit attention masks. |

## Execution order under the current eval-only constraint

1. Preserve v1 data and reproduce its report deterministically.
2. Re-run SOC v2 to a versioned JSONL with raw-response/parser audit and an
   item manifest hash.  The generator now sorts all set-derived choices so a
   fixed seed denotes the same benchmark on WSL and Linux.
3. Run 1.5B and 3B ENG main/robust ladders; combine with v1 7B only after
   validating matching task, seed, and token-accounting settings.
4. Run deterministic recovery and Dec-Bus token instrumentation.
5. Produce confidence intervals and a replication report distinguishing direct,
   scaled, simulated, and extrapolated evidence.

The adapter-based R-MoE arm has already been trained on the Windows WSL node;
only its incomplete evaluation may resume.  No new training run is authorized
without explicit approval.

# Expert Training Recipe (validated 2026-07-05/06)

Social-MoE experts (NormExpert/HateExpert/EmotionExpert) are LoRA specialists trained with
**completion-only instruction tuning** — loss masked to answer tokens only (labels=-100 on the
prompt). This is the load-bearing detail: plain-LM objective *hurt* task accuracy (-4.5%,
exp006), completion-only flipped it (+6 on hate, exp007).

- Trainer: shared-infra `k8s/training/realdata-training-job.yaml` (env-driven; PMAP maps
  social-moe -> tweet_eval_hate; extend PMAP for emotion/civil_comments experts).
- Data: gs://blaze-ml-models/datasets/{tweet_eval_hate,tweet_eval_emotion,civil_comments,
  go_emotions,hate_speech}.
- Boundary (exp008/exp009): judgment-type tasks get ~0 from CoT-style inference mechanisms at
  any scale tested (1.1B-14B) — expert quality comes from the fine-tune, not inference wrappers.
  Norm-constrained decoding (CNG) and multi-agent orchestration remain future work.

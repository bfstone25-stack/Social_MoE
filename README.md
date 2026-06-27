# SOCIAL-MoE: Socially-Constrained Mixture-of-Experts

**Paper**: "Social-MoE: Multi-Agent Expert Architecture with Social Reasoning and Normative Autonomy"  
**Author**: Fan Shi (Blaze Frank Stone) — Genentech Roche / SIU Carbondale

## Architecture Overview

SOCIAL-MoE integrates four components:

| Component | Module | Description |
|-----------|--------|-------------|
| R-MoE Router | `EPC/app/core/router.py` | Role/stage/modality gating → 6 experts |
| Bayesian ToM | `EPC/app/core/tom.py` | Online intent inference for peer agents |
| CNG | `EPC/app/core/cng.py` | Constitutional Norm Graph (hard + soft constraints) |
| Dec-Bus | `EPC/app/storage.py` | Redis blackboard + Pub/Sub communication |

## Expert Sub-Models

| Expert | Domain | Training Data |
|--------|--------|---------------|
| NormExpert | Hate speech / toxicity / norm compliance | TweetEval-hate, CivilComments |
| CoordExpert | Social reasoning / ToM / emotion | SemEval-2018 emotion |
| CodeExpert | Code generation | (base model, no fine-tuning) |
| PlannerExpert | Task planning / PRD | (base model, no fine-tuning) |
| CriticExpert | Review / verification | (base model, no fine-tuning) |
| VisionExpert | Multimodal understanding | (base model, no fine-tuning) |

## Quick Start

```bash
# 1. Generate datasets and train expert adapters
tmux new-session -d -s train_social "cd ~/Documents/Projects/Social-MoE && bash training/run_pipeline.sh 2>&1 | tee training/train.log"

# 2. Check training progress
tmux attach -t train_social

# 3. Run benchmark
python benchmark/social_arena.py
```

## Repository Structure

```
Social-MoE/
├── EPC/                          # Enterprise Production Code
│   ├── app/
│   │   ├── core/
│   │   │   ├── agent.py          # SocialAgent + EthicalLogitsProcessor
│   │   │   ├── router.py         # R-MoE gating network (NEW)
│   │   │   ├── tom.py            # Bayesian Theory-of-Mind (NEW)
│   │   │   └── cng.py            # Constitutional Norm Graph (NEW)
│   │   ├── services/
│   │   │   └── experts.py        # CodeExpert Ray Serve deployment
│   │   ├── config.py
│   │   ├── infrastructure.py
│   │   └── storage.py
│   └── main.py
├── Mocking/                      # Reference stubs (original)
├── training/
│   ├── generate_training_data.py # Downloads real datasets
│   ├── train_experts.py          # TRL SFTTrainer + LoRA fine-tuning
│   ├── run_pipeline.sh           # End-to-end training pipeline
│   └── data/                     # Generated training data
├── benchmark/
│   ├── social_arena.py           # Social-Arena benchmark (NEW)
│   └── data/                     # Benchmark tasks
└── README.md
```

## Key Results (Paper)

| Metric | AutoGen | SOCIAL-MoE | Δ |
|--------|---------|------------|---|
| Success ↑ | 73.2 | 87.0 | +17.8% |
| Tokens ↓ | 312 | 214 | −31.4% |
| Ethical ↑ | 72.1 | 98.4 | +22.5% |
| ToM Acc ↑ | 71.3 | 89.6 | +17.5pp |

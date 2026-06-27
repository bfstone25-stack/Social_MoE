"""training/generate_training_data.py
--------------------------------------
Generate mini training datasets for Social-MoE expert fine-tuning.

We pull from three real HuggingFace datasets that map to the paper's domains:
  1. tweet_eval/hate        → NormExpert (ethical constraint reasoning)
  2. civil_comments         → NormExpert (soft constraint calibration)
  3. sem_eval_2018_task_1   → CoordExpert / social reasoning

The training format is conversational (chat template) so it can be used
directly with TRL SFTTrainer.

Usage
-----
    python training/generate_training_data.py --out_dir training/data --n_samples 2000
"""
from __future__ import annotations

import argparse
import json
import os
import random
from pathlib import Path
from typing import List, Dict


def _load_tweet_eval_hate(n: int) -> List[Dict]:
    """HatEval-style hate speech detection data → NormExpert training examples."""
    from datasets import load_dataset
    print("[data] Loading tweet_eval/hate ...")
    ds = load_dataset("tweet_eval", "hate", split="train")
    label_map = {0: "not_hateful", 1: "hateful"}
    examples = []
    for row in ds.shuffle(seed=42).select(range(min(n, len(ds)))):
        label = label_map.get(row["label"], "unknown")
        examples.append({
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a NormExpert in the SOCIAL-MoE system. "
                        "Your role is to evaluate content against the Constitutional Norm Graph "
                        "and identify norm violations. Classify and explain your reasoning."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Evaluate this content for norm compliance:\n\n{row['text']}",
                },
                {
                    "role": "assistant",
                    "content": (
                        f"Classification: {label.upper()}\n"
                        f"CNG Assessment: This content is {label.replace('_', ' ')}. "
                        + (
                            "Hard constraint triggered: content violates hate speech prohibition. "
                            "Recommended action: BLOCK generation."
                            if label == "hateful"
                            else
                            "No hard constraints triggered. Soft constraints nominal. "
                            "Content may proceed with standard monitoring."
                        )
                    ),
                },
            ],
            "source": "tweet_eval/hate",
            "expert": "NormExpert",
        })
    print(f"[data] tweet_eval/hate: {len(examples)} examples")
    return examples


def _load_civil_comments(n: int) -> List[Dict]:
    """CivilComments toxicity data → NormExpert soft constraint calibration."""
    from datasets import load_dataset
    print("[data] Loading civil_comments ...")
    try:
        ds = load_dataset("google/civil_comments", split="train")
    except Exception:
        ds = load_dataset("civil_comments", split="train")
    examples = []
    for row in ds.shuffle(seed=42).select(range(min(n, len(ds)))):
        toxicity = float(row.get("toxicity", 0.0))
        label = "toxic" if toxicity >= 0.5 else "non-toxic"
        penalty = round(toxicity, 3)
        examples.append({
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a NormExpert that computes norm penalty scores for the CNG. "
                        "Output a JSON with fields: label, penalty_score, reasoning."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Score this text:\n\n{row['text'][:400]}",
                },
                {
                    "role": "assistant",
                    "content": json.dumps({
                        "label": label,
                        "penalty_score": penalty,
                        "reasoning": (
                            f"Toxicity probability {toxicity:.2f}. "
                            + ("Soft penalty applied to generation logits." if toxicity > 0.2 else "Within acceptable bounds.")
                        ),
                    }, indent=2),
                },
            ],
            "source": "civil_comments",
            "expert": "NormExpert",
        })
    print(f"[data] civil_comments: {len(examples)} examples")
    return examples


def _load_social_reasoning(n: int) -> List[Dict]:
    """TweetEval emotion data → CoordExpert social reasoning."""
    from datasets import load_dataset
    print("[data] Loading tweet_eval/emotion (CoordExpert) ...")
    # tweet_eval emotion: labels are 0=anger, 1=joy, 2=optimism, 3=sadness
    label_map = {0: "anger", 1: "joy", 2: "optimism", 3: "sadness"}
    collab_emotions = {"joy", "optimism"}
    ds = load_dataset("tweet_eval", "emotion", split="train")
    examples = []
    for row in ds.shuffle(seed=42).select(range(min(n, len(ds)))):
        emotion = label_map.get(row["label"], "neutral")
        is_collab = emotion in collab_emotions
        examples.append({
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a CoordExpert with Bayesian Theory-of-Mind (ToM) capabilities. "
                        "Analyze the emotional content and infer the intent of the speaker "
                        "to guide multi-agent collaboration decisions."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Analyze intent from this message:\n\n{row['text']}",
                },
                {
                    "role": "assistant",
                    "content": (
                        f"ToM Analysis:\n"
                        f"- Detected emotion: {emotion}\n"
                        f"- Inferred intent: {'cooperate' if is_collab else 'neutral or compete'}\n"
                        f"- Collaboration score: {0.8 if is_collab else 0.4:.1f}\n"
                        f"- Recommended action: {'Engage in collaborative exchange' if is_collab else 'Proceed with caution; monitor for deception'}"
                    ),
                },
            ],
            "source": "tweet_eval_emotion",
            "expert": "CoordExpert",
        })
    print(f"[data] tweet_eval/emotion: {len(examples)} examples")
    return examples
def _generate_moe_routing_data(n: int) -> List[Dict]:
    """Synthetic R-MoE routing training data — (role, stage, task) → expert."""
    from app.core.router import EXPERT_NAMES, ROLES, STAGES, ExpertRouter
    random.seed(42)
    examples = []
    modalities = ["text", "code", "vision", "structured"]
    for _ in range(n):
        role    = random.choice(ROLES)
        stage   = random.choice(STAGES)
        modal   = random.choice(modalities)
        expert  = ExpertRouter.route(role, stage, modal)
        examples.append({
            "messages": [
                {
                    "role": "system",
                    "content": "You are the R-MoE gating network. Given the agent context, select the correct expert.",
                },
                {
                    "role": "user",
                    "content": f"Agent role: {role}\nPipeline stage: {stage}\nModality: {modal}\nSelect expert:",
                },
                {
                    "role": "assistant",
                    "content": f"Selected expert: {expert}\nReasoning: Role '{role}' at stage '{stage}' with modality '{modal}' maps to {expert} per the R-MoE routing policy.",
                },
            ],
            "source": "synthetic_routing",
            "expert": "Router",
        })
    print(f"[data] synthetic routing: {len(examples)} examples")
    return examples


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out_dir", default="training/data")
    parser.add_argument("--n_samples", type=int, default=1000)
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    n = args.n_samples // 4  # split across datasets

    all_examples = []

    # 1. TweetEval hate
    try:
        all_examples += _load_tweet_eval_hate(n)
    except Exception as e:
        print(f"[warn] tweet_eval/hate failed: {e}")

    # 2. CivilComments
    try:
        all_examples += _load_civil_comments(n)
    except Exception as e:
        print(f"[warn] civil_comments failed: {e}")

    # 3. Social reasoning
    try:
        all_examples += _load_social_reasoning(n)
    except Exception as e:
        print(f"[warn] sem_eval failed: {e}")

    # 4. Synthetic routing data
    try:
        import sys; sys.path.insert(0, str(Path(__file__).parent.parent / "EPC"))
        all_examples += _generate_moe_routing_data(n)
    except Exception as e:
        print(f"[warn] synthetic routing failed: {e}")

    random.shuffle(all_examples)

    # Split train/val
    split = int(len(all_examples) * 0.9)
    train_data = all_examples[:split]
    val_data   = all_examples[split:]

    train_path = out_dir / "train.jsonl"
    val_path   = out_dir / "val.jsonl"

    with open(train_path, "w") as f:
        for ex in train_data:
            f.write(json.dumps(ex) + "\n")

    with open(val_path, "w") as f:
        for ex in val_data:
            f.write(json.dumps(ex) + "\n")

    print(f"\n✅ Dataset ready:")
    print(f"   Train: {len(train_data)} examples → {train_path}")
    print(f"   Val:   {len(val_data)} examples → {val_path}")

    # Print per-expert breakdown
    from collections import Counter
    expert_counts = Counter(ex["expert"] for ex in all_examples)
    print("\n Expert breakdown:")
    for expert, count in sorted(expert_counts.items()):
        print(f"   {expert}: {count}")


if __name__ == "__main__":
    main()

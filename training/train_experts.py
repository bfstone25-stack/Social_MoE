"""training/train_experts.py
------------------------------
Fine-tune Social-MoE expert sub-models using TRL SFTTrainer + LoRA (PEFT).

Paper: Each expert in the R-MoE layer is a specialized LLM fine-tuned on
domain-specific data.  We produce two expert sub-models:
  1. NormExpert   — fine-tuned on hate/toxicity data (CNG reasoning)
  2. CoordExpert  — fine-tuned on emotion/ToM data

Both use the same base model (TinyLlama-1.1B for feasibility on 12GB GPU)
with LoRA adapters, so they share weights efficiently.

Constraints (12GB GTX 1660 Ti):
  batch_size=1, grad_accum=16, max_seq_length=512, fp16=True, 4-bit quant
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import torch
from datasets import Dataset
from peft import LoraConfig, TaskType
from transformers import AutoTokenizer, TrainingArguments, BitsAndBytesConfig
from trl import SFTTrainer, SFTConfig


BASE_MODEL = os.getenv("BASE_MODEL", "TinyLlama/TinyLlama-1.1B-Chat-v1.0")
MLFLOW_URI = os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000")


def load_jsonl(path: str, expert_filter: str | None = None) -> Dataset:
    """Load a JSONL file, optionally filtering by expert field."""
    records = []
    with open(path) as f:
        for line in f:
            row = json.loads(line.strip())
            if expert_filter is None or row.get("expert") == expert_filter:
                records.append(row)
    print(f"[data] Loaded {len(records)} rows from {path}"
          + (f" (expert={expert_filter})" if expert_filter else ""))
    return Dataset.from_list(records)


def format_messages(example: dict) -> dict:
    """Convert messages list to a single 'text' field using chat template."""
    msgs = example.get("messages", [])
    parts = []
    for msg in msgs:
        role = msg["role"]
        content = msg["content"]
        if role == "system":
            parts.append(f"<|system|>\n{content}</s>")
        elif role == "user":
            parts.append(f"<|user|>\n{content}</s>")
        elif role == "assistant":
            parts.append(f"<|assistant|>\n{content}</s>")
    return {"text": "\n".join(parts)}


def train_expert(
    expert_name: str,
    train_path: str,
    val_path: str,
    output_dir: str,
    base_model: str = BASE_MODEL,
    max_steps: int = 200,
):
    print(f"\n{'='*60}")
    print(f"Training expert: {expert_name}")
    print(f"Base model: {base_model}")
    print(f"Output: {output_dir}")
    print(f"{'='*60}\n")

    # ── MLflow tracking ────────────────────────────────────────────────────────
    try:
        import mlflow
        mlflow.set_tracking_uri(MLFLOW_URI)
        mlflow.set_experiment("social-moe-expert-training")
        mlflow.start_run(run_name=f"{expert_name}_finetune")
        mlflow.log_params({
            "expert": expert_name,
            "base_model": base_model,
            "max_steps": max_steps,
        })
        use_mlflow = True
    except Exception as e:
        print(f"[warn] MLflow unavailable: {e}")
        use_mlflow = False

    # ── Load tokenizer ─────────────────────────────────────────────────────────
    tokenizer = AutoTokenizer.from_pretrained(base_model, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    # ── Load datasets ──────────────────────────────────────────────────────────
    train_ds = load_jsonl(train_path, expert_filter=expert_name)
    val_ds   = load_jsonl(val_path,   expert_filter=expert_name)

    if len(train_ds) == 0:
        print(f"[warn] No training data for {expert_name} — skipping.")
        return

    train_ds = train_ds.map(format_messages)
    val_ds   = val_ds.map(format_messages)

    # ── Quantization (4-bit for 12GB GPU) ─────────────────────────────────────
    bnb_config = None
    if torch.cuda.is_available():
        bnb_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True,
        )

    # ── LoRA config ────────────────────────────────────────────────────────────
    lora_config = LoraConfig(
        task_type=TaskType.CAUSAL_LM,
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        target_modules=["q_proj", "v_proj", "k_proj", "o_proj"],
        bias="none",
    )

    # ── Training arguments ─────────────────────────────────────────────────────
    sft_config = SFTConfig(
        output_dir=output_dir,
        max_steps=max_steps,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=16,
        learning_rate=2e-4,
        fp16=torch.cuda.is_available(),
        logging_steps=10,
        save_steps=100,
        eval_steps=50,
        eval_strategy="steps",
        warmup_ratio=0.05,
        lr_scheduler_type="cosine",
        report_to=["mlflow"] if use_mlflow else [],
        max_seq_length=512,
        dataset_text_field="text",
        optim="paged_adamw_8bit",
        dataloader_num_workers=0,
    )

    # ── Trainer ────────────────────────────────────────────────────────────────
    trainer = SFTTrainer(
        model=base_model,
        model_init_kwargs={
            "quantization_config": bnb_config,
            "device_map": "auto" if torch.cuda.is_available() else None,
            "trust_remote_code": True,
        },
        args=sft_config,
        train_dataset=train_ds,
        eval_dataset=val_ds if len(val_ds) > 0 else None,
        peft_config=lora_config,
        tokenizer=tokenizer,
    )

    print(f"[train] Starting {expert_name} training ...")
    trainer.train()

    # Save adapter
    adapter_path = os.path.join(output_dir, "final_adapter")
    trainer.save_model(adapter_path)
    tokenizer.save_pretrained(adapter_path)
    print(f"[train] ✅ {expert_name} adapter saved to {adapter_path}")

    if use_mlflow:
        mlflow.log_artifact(adapter_path)
        mlflow.end_run()


def main():
    parser = argparse.ArgumentParser(description="Train Social-MoE expert sub-models")
    parser.add_argument("--train_path", default="training/data/train.jsonl")
    parser.add_argument("--val_path",   default="training/data/val.jsonl")
    parser.add_argument("--out_dir",    default="training/outputs")
    parser.add_argument("--base_model", default=BASE_MODEL)
    parser.add_argument("--max_steps",  type=int, default=200)
    parser.add_argument(
        "--experts",
        nargs="+",
        default=["NormExpert", "CoordExpert"],
        help="Which experts to train",
    )
    args = parser.parse_args()

    for expert in args.experts:
        expert_out = os.path.join(args.out_dir, expert.lower())
        os.makedirs(expert_out, exist_ok=True)
        train_expert(
            expert_name=expert,
            train_path=args.train_path,
            val_path=args.val_path,
            output_dir=expert_out,
            base_model=args.base_model,
            max_steps=args.max_steps,
        )

    print("\n🎉 All expert training complete.")
    print(f"Outputs: {args.out_dir}/")


if __name__ == "__main__":
    main()

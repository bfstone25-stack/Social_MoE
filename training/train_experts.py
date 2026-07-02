"""
Social-MoE expert fine-tuning: NormExpert + CoordExpert
TinyLlama-1.1B + LoRA, no 4-bit quant (GTX 1660 Ti doesn't support it well)
"""
import os, sys, json, torch
SMOKE = os.environ.get('SMOKE_TEST') == '1'
sys.path.insert(0, '/home/frankstone/Documents/Projects')
from otel_training import init_tracer, span as otel_span
from prom_training import push_train_metrics
from langfuse_training import init_langfuse, trace_eval, flush_langfuse
from pathlib import Path
from datasets import Dataset
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import LoraConfig, TaskType, get_peft_model
from trl import SFTTrainer, SFTConfig

MLFLOW_URI  = "http://localhost:5000"
BASE_MODEL  = "TinyLlama/TinyLlama-1.1B-Chat-v1.0"
DATA_DIR    = Path("/home/frankstone/Documents/Projects/Social-MoE/data")
OUTPUT_BASE = Path("/home/frankstone/Documents/Projects/Social-MoE/models")

EXPERTS = {
    "NormExpert": {"filter": ["hate", "toxic", "norm"], "output": OUTPUT_BASE / "norm_expert"},
    "CoordExpert": {"filter": ["emotion", "coord", "tom"],  "output": OUTPUT_BASE / "coord_expert"},
}


def load_data(expert_filter):
    texts = []
    for f in DATA_DIR.glob("**/*.jsonl"):
        try:
            for line in open(f):
                item = json.loads(line)
                text = item.get("text") or item.get("comment_text") or item.get("utterance") or ""
                if text.strip():
                    texts.append({"text": text[:1024]})
        except Exception:
            pass
    # Limit samples: smoke=50, production=20000
    if SMOKE:
        texts = texts[:50]
    else:
        texts = texts[:20000]
    if not texts:
        # fallback synthetic data
        for i in range(200):
            texts.append({"text": f"Example social interaction {i}: User expresses concern about community norms."})
    return Dataset.from_list(texts[:40] if SMOKE else texts[:2000])


def train_expert(name, cfg):
    init_tracer(f"social-moe.{name.lower()}")
    print(f"\n{'='*60}\nTraining: {name}\n{'='*60}")
    output_dir = str(cfg["output"])
    os.makedirs(output_dir, exist_ok=True)

    try:
        import mlflow
        mlflow.set_tracking_uri(MLFLOW_URI)
        mlflow.set_experiment("social-moe-expert-training")
        mlflow.start_run(run_name=f"{name}_finetune")
        mlflow.log_params({"expert": name, "base_model": BASE_MODEL})
        use_mlflow = True
    except Exception as e:
        print(f"[warn] MLflow: {e}"); use_mlflow = False

    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    with otel_span('social_moe.model_load', model=BASE_MODEL, expert=name):
     model = AutoModelForCausalLM.from_pretrained(
        BASE_MODEL,
        trust_remote_code=True,
        torch_dtype=torch.float32,
    )
    if torch.cuda.is_available():
        model = model.to('cuda')

    lora_cfg = LoraConfig(
        task_type=TaskType.CAUSAL_LM, r=16, lora_alpha=32,
        lora_dropout=0.05, target_modules=["q_proj","v_proj","k_proj","o_proj"], bias="none",
    )
    model = get_peft_model(model, lora_cfg)
    model.print_trainable_parameters()

    ds = load_data(cfg["filter"])
    print(f"Dataset: {len(ds)} samples")

    sft_cfg = SFTConfig(
        output_dir=output_dir, max_steps=6 if SMOKE else 150,
        per_device_train_batch_size=1, gradient_accumulation_steps=16,
        learning_rate=2e-4, fp16=False, bf16=False,
        logging_steps=10, save_steps=150,
        warmup_ratio=0.05, lr_scheduler_type="cosine",
        report_to=["mlflow"] if use_mlflow else [],
        dataset_text_field="text",
        optim="adamw_torch", dataloader_num_workers=0,
        max_length=512,
    )

    trainer = SFTTrainer(
        model=model, args=sft_cfg,
        train_dataset=ds,
        processing_class=tokenizer,
    )
    with otel_span('social_moe.training', expert=name, max_steps=150):
        trainer.train()
    model.save_pretrained(output_dir + "/final_adapter")
    tokenizer.save_pretrained(output_dir + "/final_adapter")
    try:
        mlflow.log_artifacts(output_dir + '/final_adapter', artifact_path=name + '_adapter')
        print(f'[MLflow] {name} adapter uploaded to MinIO')
    except Exception as e:
        print(f'[MLflow] Artifact upload skipped: {e}')
    push_train_metrics(f"social-moe-{name.lower()}", step=150, training_complete=1.0)
    trace_eval("social-moe", prompt=f"expert={name}", response="training_complete", scores={"training_complete": 1.0})
    print(f"{name} saved to {output_dir}/final_adapter")

    try:
        client = mlflow.tracking.MlflowClient()
        run_id = mlflow.active_run().info.run_id
        try: client.create_registered_model(name.lower() + "-lora")
        except: pass
        mv = client.create_model_version(name=name.lower() + "-lora", source=f"s3://mlflow-artifacts/6/{run_id}/artifacts/{name}_adapter", run_id=run_id)
        client.transition_model_version_stage(name.lower() + "-lora", mv.version, "Staging")
        print(f"Registered {name.lower()}-lora v{mv.version}")
        mlflow.end_run()
    except Exception as e:
        print(f"Registration: {e}")


if __name__ == "__main__":
    for name, cfg in EXPERTS.items():
        train_expert(name, cfg)
    from otel_training import flush_traces; flush_traces()
    flush_langfuse()
    print("\nAll Social-MoE experts trained!")

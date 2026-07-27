"""参数隔离专家训练器 —— 严格按 exp007 验证过的配方:completion-only。

关键(exp006 的血泪): 纯 LM 目标(整段算 loss)会伤任务准确率(-4.5%);
必须只对 assistant 答案段算 loss(unsloth 的 train_on_responses_only 做掩码)。
夜里 train_app.py 那条线是纯 LM 目标,这里不复用它,专门写对配方。

用法: python train_expert.py --tag a   (读 expert_data_a.jsonl → ~/models/lora/arena-expert-a)
规模: ~80 样本 × 2 epochs, seq1024, 3060 上约 10-15 分钟/个。
"""
import argparse
import json
import os

ap = argparse.ArgumentParser()
ap.add_argument("--tag", required=True, choices=["a", "b"])
ap.add_argument("--epochs", type=int, default=2)
args = ap.parse_args()

BASE = "unsloth/Qwen2.5-7B-Instruct-bnb-4bit"
DATA = f"expert_data_{args.tag}.jsonl"
OUT = os.path.expanduser(f"~/models/lora/arena-expert-{args.tag}")

from unsloth import FastLanguageModel
from unsloth.chat_templates import train_on_responses_only
from datasets import Dataset
from trl import SFTTrainer, SFTConfig

model, tok = FastLanguageModel.from_pretrained(
    model_name=BASE, max_seq_length=1024, load_in_4bit=True)
model = FastLanguageModel.get_peft_model(
    model, r=16, lora_alpha=16, lora_dropout=0,
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                    "gate_proj", "up_proj", "down_proj"])

rows = [json.loads(l) for l in open(DATA)]
def to_text(r):
    msgs = [{"role": "user", "content": r["prompt"]},
            {"role": "assistant", "content": r["solution"]}]
    return {"text": tok.apply_chat_template(msgs, tokenize=False)}
ds = Dataset.from_list([to_text(r) for r in rows])

trainer = SFTTrainer(
    model=model, processing_class=tok, train_dataset=ds,   # TRL 新版必须 processing_class
    args=SFTConfig(per_device_train_batch_size=1, gradient_accumulation_steps=8,
                   num_train_epochs=args.epochs, learning_rate=2e-4,
                   logging_steps=5, output_dir=OUT + "-ckpt", bf16=True, seed=42,
                   max_length=1024, dataset_text_field="text"))
# completion-only 掩码:只对 assistant 段算 loss(Qwen chat template 标记)
trainer = train_on_responses_only(
    trainer,
    instruction_part="<|im_start|>user\n",
    response_part="<|im_start|>assistant\n")
trainer.train()
model.save_pretrained(OUT)
tok.save_pretrained(OUT)
print(f"[train] saved adapter -> {OUT}")

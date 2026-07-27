"""Social-Arena-Mini 共享底座推理服务(win 3060 上跑) — v2。

v2 新增(缩放梯队 + 参数隔离专家 两条线都靠它):
- 环境变量 MODEL 选底座(默认 7B;梯队跑 1.5B/3B/14B 时由编排脚本重启本服务切换);
- 环境变量 ADAPTERS="name=path,name2=path2" 预载 LoRA 适配器,
  请求里带 "adapter":"name" 即热切换到该专家,不带则用裸底座 —— 这就是
  exp024/025 结论"专家必须参数隔离"的运行时支撑。

其余同 v1:纯标准库 http.server + unsloth;全局锁串行;seed 可复现;超长左截断并计数。
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from unsloth import FastLanguageModel

import torch
from peft import PeftModel, get_peft_model_state_dict
from safetensors.torch import load_file

MODEL = os.environ.get("MODEL", "unsloth/Qwen2.5-7B-Instruct-bnb-4bit")
MAX_SEQ = int(os.environ.get("MAX_SEQ", "8192"))
PROMPT_CAP = int(os.environ.get("PROMPT_CAP", "6800"))

print(f"[server] loading model {MODEL} ...", flush=True)
model, tok = FastLanguageModel.from_pretrained(
    model_name=MODEL, max_seq_length=MAX_SEQ, load_in_4bit=True,
)

# --- 可选:预载参数隔离专家(LoRA adapter 热切换) ---
ADAPTERS = {}
for spec in filter(None, os.environ.get("ADAPTERS", "").split(",")):
    name, path = spec.split("=", 1)
    try:
        # FastLanguageModel returns a Transformers model with PeftAdapterMixin.
        # With the WSL Transformers 5 / PEFT 0.19 pair, that mixin injects a
        # newly named adapter but does not remap default checkpoint keys, which
        # silently leaves all LoRA weights freshly initialized.  Wrapping the
        # first adapter in PeftModel and using its loader for subsequent ones
        # preserves the documented checkpoint-key remapping behavior.
        if not ADAPTERS:
            model = PeftModel.from_pretrained(
                model, path, adapter_name=name, local_files_only=True,
            )
        else:
            model.load_adapter(path, adapter_name=name, local_files_only=True)

        saved = load_file(os.path.join(path, "adapter_model.safetensors"), device="cpu")
        loaded = get_peft_model_state_dict(model, adapter_name=name)
        if saved.keys() != loaded.keys() or any(
            not torch.equal(saved[key].cpu(), loaded[key].cpu()) for key in saved
        ):
            raise RuntimeError("adapter checkpoint verification failed")
        ADAPTERS[name] = path
        print(f"[server] adapter verified: {name} <- {path}", flush=True)
    except Exception as e:
        raise RuntimeError(f"adapter {name} load failed: {e}") from e
FastLanguageModel.for_inference(model)
if ADAPTERS:
    model.disable_adapter_layers()   # 默认裸底座
print("[server] model ready", flush=True)

LOCK = threading.Lock()
STATS = {"requests": 0, "truncations": 0, "model": MODEL,
         "adapters": list(ADAPTERS)}


def _set_adapter(name):
    """切换到指定专家;None = 裸底座。失败不崩,只记日志(实验须能降级)。"""
    if not ADAPTERS:
        return
    try:
        if name and name in ADAPTERS:
            model.set_adapter(name)
            model.enable_adapter_layers()
        else:
            model.disable_adapter_layers()
    except Exception as e:
        print(f"[server] adapter switch({name}) failed: {e}", flush=True)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self._send(json.dumps({"ok": True, **STATS}).encode())

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        req = json.loads(self.rfile.read(n))
        msgs = req["messages"]
        max_tokens = int(req.get("max_tokens", 384))
        temp = float(req.get("temperature", 0.7))
        seed = req.get("seed")
        adapter = req.get("adapter")

        with LOCK:
            STATS["requests"] += 1
            _set_adapter(adapter)
            if seed is not None:
                torch.manual_seed(int(seed))
            encoded = tok.apply_chat_template(
                msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True,
            )
            # Qwen's pad token is its EOS token.  Passing an explicit mask is
            # therefore required: Transformers cannot infer padding from IDs
            # and otherwise emits a reliability warning / may attend wrongly.
            ids = encoded["input_ids"].to("cuda")
            attention_mask = encoded.get("attention_mask")
            if attention_mask is None:
                attention_mask = torch.ones_like(ids)
            else:
                attention_mask = attention_mask.to("cuda")
            truncated = False
            if ids.shape[1] > PROMPT_CAP:
                ids = ids[:, -PROMPT_CAP:]
                attention_mask = attention_mask[:, -PROMPT_CAP:]
                truncated = True
                STATS["truncations"] += 1
            out = model.generate(
                input_ids=ids, attention_mask=attention_mask, max_new_tokens=max_tokens,
                temperature=max(temp, 1e-4), do_sample=temp > 0, top_p=0.9,
                pad_token_id=tok.eos_token_id,
            )
            text = tok.decode(out[0][ids.shape[1]:], skip_special_tokens=True)
            usage = {"prompt_tokens": int(ids.shape[1]),
                     "completion_tokens": int(out.shape[1] - ids.shape[1])}
        self._send(json.dumps(
            {"text": text, "usage": usage, "truncated": truncated}).encode())

    def _send(self, body: bytes):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print("[server] listening on :8008", flush=True)
    ThreadingHTTPServer(("0.0.0.0", 8008), Handler).serve_forever()

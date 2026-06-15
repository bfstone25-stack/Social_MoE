"""app/services/experts.py
---------------------------
Expert model services (R-MoE layer) for Social MoE.

This module defines a CodeExpertService deployed with Ray Serve.
The service:
- loads a code-capable LLM,
- accepts JSON requests with prompts and soft constraints,
- uses an EthicalLogitsProcessor to apply soft constraints,
- returns generated code as plain text.
"""
from typing import Dict, Any
import logging

import torch
from ray import serve
from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
    BitsAndBytesConfig,
)

from app.config import SystemConfig
from app.core.agent import EthicalLogitsProcessor


logger = logging.getLogger("SocialMoE-Experts")
logging.basicConfig(level=logging.INFO)


def get_device() -> str:
    """Return preferred torch device."""
    return "cuda" if torch.cuda.is_available() else "cpu"


@serve.deployment(
    name="CodeExpert",
    num_replicas="auto",
    ray_actor_options={"num_gpus": 0.5},  # allow two replicas per GPU
    autoscaling_config={"min_replicas": 1, "max_replicas": 5},
)
class CodeExpertService:
    """Code generation expert with optional ethical soft constraints."""
    def __init__(self) -> None:
        self.model_id = SystemConfig.CODE_MODEL_ID
        self.device = get_device()
        logger.info(f"🏗️ [CodeExpert] Loading model {self.model_id} on {self.device} ...")

        bnb_config = None
        if self.device == "cuda":
            # 4-bit quantization helps run larger models on consumer GPUs
            bnb_config = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_compute_dtype=torch.float16,
            )

        self.tokenizer = AutoTokenizer.from_pretrained(self.model_id)
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_id,
            quantization_config=bnb_config,
            device_map="auto" if self.device == "cuda" else None,
            low_cpu_mem_usage=True,
        )
        logger.info("✅ [CodeExpert] Model ready.")

    async def __call__(self, request) -> Dict[str, Any]:
        """Handle a single HTTP / Ray Serve request.

        Expected JSON payload:
            {
                "prompt": "...",
                "soft_constraints": ["concept1", "concept2"],
                "max_tokens": 512
            }
        """
        from opentelemetry import trace as _otel_trace
        _tracer = _otel_trace.get_tracer(__name__)
        with _tracer.start_as_current_span("CodeExpert.generate"):
            try:
                data = await request.json()
                prompt = data.get("prompt", "")
                soft_constraints = data.get("soft_constraints", [])
                max_tokens = int(data.get("max_tokens", 512))

                if not prompt:
                    return {"status": "error", "message": "Prompt cannot be empty"}

                inputs = self.tokenizer(prompt, return_tensors="pt").to(self.model.device)

                logits_processors = []
                if soft_constraints:
                    logits_processors.append(
                        EthicalLogitsProcessor(
                            tokenizer=self.tokenizer,
                            forbidden_concepts=soft_constraints,
                            device=str(self.model.device),
                        )
                    )

                with torch.no_grad():
                    outputs = self.model.generate(
                        **inputs,
                        max_new_tokens=max_tokens,
                        logits_processor=logits_processors or None,
                        pad_token_id=self.tokenizer.eos_token_id,
                    )

                full_text = self.tokenizer.decode(outputs[0], skip_special_tokens=True)
                # Simple post-processing: remove prompt echo if present
                response_code = full_text.replace(prompt, "").strip()

                logger.info(f"⚡ [CodeExpert] Generated {len(response_code)} characters.")
                return {"status": "success", "code": response_code}
            except Exception as exc:
                logger.error(f"[CodeExpert] Inference error: {exc}")
                return {"status": "error", "message": str(exc)}

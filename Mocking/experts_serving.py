"""
experts_serving.py
------------------
Ray Serve deployments for SOCIAL-MoE experts (R-MoE shared expert layer).

We define two example experts:
- CodeExpertService: code generation expert (e.g. CodeLlama, StarCoder).
- VisualExpertService: vision-understanding expert (e.g. LLaVA).

Key ideas:
- Experts are shared across many agents (Mixture-of-Experts);
- Autoscaling is handled by Ray Serve;
- Each expert is a single responsibility microservice.

This file is written as a realistic reference implementation, not a toy stub.
"""

import base64
import io
import logging
import os
from typing import Dict, Any

import ray
from ray import serve
from PIL import Image

import torch
from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
    AutoProcessor,
    AutoModelForVision2Seq,
    BitsAndBytesConfig,
)

from config import SystemConfig
from observability import tracer


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("SocialMoE-Experts")


def get_device() -> str:
    """
    Decide which device to use.

    In real production you might:
    - pin experts to specific GPU ids,
    - use MIG / multi-instance GPUs,
    - or run CPU-only in constrained environments.
    """
    return "cuda" if torch.cuda.is_available() else "cpu"


@serve.deployment(
    name="CodeExpert",
    num_replicas="auto",  # let autoscaler decide
    ray_actor_options={"num_gpus": 1.0},
    autoscaling_config={
        "min_replicas": 1,
        "max_replicas": 10,
        "target_num_ongoing_requests_per_replica": 5,
    },
)
class CodeExpertService:
    """
    R-MoE code generation expert.

    This service:
    - loads a code-capable LLM (e.g. CodeLlama),
    - receives a JSON payload with prompt + constraints,
    - optionally instantiates an EthicalLogitsProcessor (soft constraints),
    - returns generated code as plain text.
    """

    def __init__(self):
        self.model_id = SystemConfig.CODE_MODEL_ID
        self.device = get_device()

        logger.info(f"🏗️ [CodeExpert] Loading model {self.model_id} on {self.device}...")

        try:
            # 4-bit quantization for GPU efficiency (optional)
            bnb_config = (
                BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_compute_dtype=torch.float16,
                )
                if self.device == "cuda"
                else None
            )

            self.tokenizer = AutoTokenizer.from_pretrained(self.model_id)
            self.model = AutoModelForCausalLM.from_pretrained(
                self.model_id,
                quantization_config=bnb_config,
                torch_dtype=torch.float16 if self.device == "cuda" else torch.float32,
                device_map="auto" if self.device == "cuda" else None,
                low_cpu_mem_usage=True,
            )

            logger.info("✅ [CodeExpert] Model loaded.")
        except Exception as e:
            logger.critical(f"❌ [CodeExpert] Failed to load model: {e}")
            raise e

    async def __call__(self, request) -> Dict[str, Any]:
        """
        Handle a single HTTP / Ray Serve request.

        Expected JSON payload:
        {
            "prompt": "...",                # required
            "soft_constraints": ["..."],    # optional, list[str]
            "max_tokens": 512,              # optional
            "temperature": 0.1              # optional
        }
        """
        from agent_core import EthicalLogitsProcessor  # local import to avoid cycles

        with tracer.start_as_current_span("CodeExpert.__call__"):
            try:
                data = await request.json()
                prompt = data.get("prompt", "")
                max_tokens = int(data.get("max_tokens", 512))
                temperature = float(data.get("temperature", 0.1))
                soft_constraints = data.get("soft_constraints", [])

                if not prompt:
                    return {"status": "error", "message": "Prompt cannot be empty"}

                # Tokenize and move to correct device
                inputs = self.tokenizer(prompt, return_tensors="pt").to(self.model.device)

                logits_processors = []
                if soft_constraints:
                    # Instantiate logits processor on expert side for performance
                    processor = EthicalLogitsProcessor(
                        tokenizer=self.tokenizer,
                        forbidden_concepts=soft_constraints,
                        penalty=50.0,
                        device=str(self.model.device),
                    )
                    logits_processors.append(processor)

                with torch.no_grad():
                    outputs = self.model.generate(
                        **inputs,
                        max_new_tokens=max_tokens,
                        temperature=temperature,
                        do_sample=(temperature > 0),
                        pad_token_id=self.tokenizer.eos_token_id,
                        logits_processor=logits_processors or None,
                    )

                full_text = self.tokenizer.decode(outputs[0], skip_special_tokens=True)
                # naive extraction: remove original prompt
                response_code = full_text.replace(prompt, "").strip()

                logger.info(f"⚡ [CodeExpert] Generated {len(response_code)} chars.")
                return {"status": "success", "code": response_code}
            except Exception as e:
                logger.error(f"⚠️ [CodeExpert] Inference error: {e}")
                return {"status": "error", "message": str(e)}


@serve.deployment(
    name="VisualExpert",
    num_replicas="auto",
    ray_actor_options={"num_gpus": 0.5},
)
class VisualExpertService:
    """
    R-MoE visual understanding expert.

    Receives a base64-encoded image and a text query, returns an image
    description or answer about the content (e.g. “where is the red box?”).
    """

    def __init__(self):
        self.model_id = SystemConfig.VISION_MODEL_ID
        self.device = get_device()

        logger.info(f"👁️ [VisualExpert] Loading model {self.model_id} on {self.device}...")
        try:
            self.processor = AutoProcessor.from_pretrained(self.model_id)
            self.model = AutoModelForVision2Seq.from_pretrained(
                self.model_id,
                torch_dtype=torch.float16 if self.device == "cuda" else torch.float32,
                low_cpu_mem_usage=True,
                device_map="auto" if self.device == "cuda" else None,
            )
            logger.info("✅ [VisualExpert] Model loaded.")
        except Exception as e:
            logger.critical(f"❌ [VisualExpert] Failed to load vision model: {e}")
            raise e

    @staticmethod
    def _decode_image(base64_string: str) -> Image.Image:
        """
        Decode a base64-encoded image string to a PIL Image.

        This keeps the HTTP interface model-agnostic: any client can send
        base64, we decode to PIL, then pass it to the HF processor.
        """
        image_data = base64.b64decode(base64_string)
        return Image.open(io.BytesIO(image_data)).convert("RGB")

    async def __call__(self, request) -> Dict[str, Any]:
        with tracer.start_as_current_span("VisualExpert.__call__"):
            try:
                data = await request.json()
                image_b64 = data.get("image_base64")
                text_query = data.get("query", "Describe this image in detail.")

                if not image_b64:
                    return {"status": "error", "message": "image_base64 is required"}

                image = self._decode_image(image_b64)

                # LLaVA-style prompt
                prompt = f"USER: <image>\n{text_query}\nASSISTANT:"

                inputs = self.processor(
                    text=prompt,
                    images=image,
                    return_tensors="pt",
                ).to(self.model.device)

                with torch.no_grad():
                    generate_ids = self.model.generate(
                        **inputs,
                        max_new_tokens=200,
                        do_sample=True,
                        temperature=0.2,
                    )

                output_text = self.processor.batch_decode(
                    generate_ids,
                    skip_special_tokens=True,
                    clean_up_tokenization_spaces=False,
                )[0]

                description = output_text.split("ASSISTANT:")[-1].strip()
                logger.info(f"👁️ [VisualExpert] Result: {description[:60]}...")
                return {"status": "success", "description": description}
            except Exception as e:
                logger.error(f"⚠️ [VisualExpert] Error: {e}")
                return {"status": "error", "message": str(e)}


if __name__ == "__main__":
    # Local test entrypoint.
    print("🚀 Starting SOCIAL-MoE expert services...")

    # In a cluster you would use ray.init(address=SystemConfig.RAY_ADDRESS)
    ray.init(ignore_reinit_error=True)

    serve.start(detached=True)

    CodeExpertService.deploy()
    VisualExpertService.deploy()

    print("✅ Experts deployed via Ray Serve. Ready to receive traffic.")

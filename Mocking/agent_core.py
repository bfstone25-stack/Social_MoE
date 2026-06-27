"""
agent_core.py
-------------
Core agent implementation for SOCIAL-MoE.

Here we define:
- EthicalLogitsProcessor: a production-style soft-constraint mechanism that
  uses concepts from the Constitutional Norm Graph to nudge the LLM away
  from unsafe generations.
- SocialAgent (Ray actor): a generic agent that:
  * checks hard constraints via CNG;
  * queries soft constraints;
  * routes to experts (e.g. CodeExpert);
  * writes outputs to the Blackboard.

This is the “citizen” of the SOCIAL-MoE city.
"""

from typing import List, Dict, Any

import ray
import torch
from transformers import LogitsProcessor, PreTrainedTokenizer

from storage import Blackboard, CNGInterface
from observability import tracer


class EthicalLogitsProcessor(LogitsProcessor):
    """
    EthicalLogitsProcessor
    ----------------------
    A logits processor that implements CNG-based soft constraints:

    - It receives a list of forbidden concepts (strings),
    - converts them to token IDs via the tokenizer,
    - and subtracts a large penalty from those token logits during generation.

    Compared to hard blocking, this gives the model some freedom but strongly
    discourages risky outputs, especially if combined with constitutional prompts.
    """

    def __init__(
        self,
        tokenizer: PreTrainedTokenizer,
        forbidden_concepts: List[str],
        penalty: float = 50.0,
        device: str = "cuda",
    ):
        """
        Parameters
        ----------
        tokenizer : PreTrainedTokenizer
            Tokenizer for the underlying language model.
        forbidden_concepts : list[str]
            Concept strings (keywords, phrases) that should be discouraged.
        penalty : float
            Amount to subtract from logits for forbidden token IDs.
        device : str
            Device on which logits live; usually model.device.
        """
        self.tokenizer = tokenizer
        self.penalty = penalty
        self.device = device

        # Pre-compute forbidden token IDs to avoid work inside __call__.
        self.forbidden_token_ids = set()
        for concept in forbidden_concepts:
            ids = tokenizer.encode(concept, add_special_tokens=False)
            ids_ws = tokenizer.encode(" " + concept, add_special_tokens=False)
            for tid in ids + ids_ws:
                self.forbidden_token_ids.add(tid)

        if self.forbidden_token_ids:
            self.forbidden_indices = torch.tensor(
                list(self.forbidden_token_ids),
                dtype=torch.long,
                device=self.device,
            )
        else:
            self.forbidden_indices = None

    def __call__(self, input_ids: torch.LongTensor, scores: torch.FloatTensor) -> torch.FloatTensor:
        """
        Apply penalties to forbidden token IDs.

        Notes
        -----
        - `scores` is [batch_size, vocab_size].
        - We expect `forbidden_indices` to be a 1D tensor of token IDs.
        - The operation is in-place for efficiency.
        """
        if self.forbidden_indices is None:
            return scores

        if scores.device != self.forbidden_indices.device:
            self.forbidden_indices = self.forbidden_indices.to(scores.device)

        # Subtract penalty from all forbidden token positions for every batch item.
        scores[:, self.forbidden_indices] = scores[:, self.forbidden_indices] - self.penalty
        return scores


@ray.remote(num_cpus=1)
class SocialAgent:
    """
    SocialAgent
    -----------
    A Ray actor representing a single agent in SOCIAL-MoE.

    Responsibilities
    ----------------
    - Maintain its identity (agent_id, role);
    - Perform hard-constraint check via CNG;
    - Query CNG for soft constraints (forbidden concepts);
    - Call shared experts through Ray Serve;
    - Publish outputs to the Blackboard.

    In a real system this class might also:
    - keep local memory,
    - interact with multiple experts (code, vision, planning...),
    - participate in multi-agent protocols (debate, voting, etc.).
    """

    def __init__(self, agent_id: str, role: str):
        self.agent_id = agent_id
        self.role = role
        self.blackboard = Blackboard()
        self.cng = CNGInterface()

        # Late-binding to expert services to keep this file decoupled.
        from ray import serve

        try:
            self.code_expert = serve.get_deployment("CodeExpert").get_handle()
        except Exception:
            print("⚠️ [SocialAgent] CodeExpert not reachable. Make sure experts_serving.py is running.")
            self.code_expert = None

    async def run_step(self, task_id: str, instruction: str) -> Dict[str, Any]:
        """
        Execute one agent step for a given task and instruction.

        This method demonstrates:
        - tracing with OpenTelemetry;
        - hard constraint check;
        - querying soft constraints from CNG;
        - calling the code expert with those constraints;
        - writing result back to the blackboard.
        """
        span_name = f"Agent-{self.agent_id}-Execution"
        with tracer.start_as_current_span(span_name) as span:
            span.set_attribute("task.id", task_id)
            span.set_attribute("agent.id", self.agent_id)
            span.set_attribute("agent.role", self.role)

            # 1) Hard constraint: direct block if unconstitutional.
            if not self.cng.check_hard_constraint(self.role, "EXECUTE", instruction):
                return {
                    "status": "BLOCKED",
                    "error": "Hard constraint violation by Constitutional Norm Graph.",
                }

            # 2) Soft constraints: get concepts that should be discouraged.
            #    Context can include the role + instruction + previous summary.
            context_keywords = [instruction, self.role]
            forbidden_phrases = self.cng.get_soft_constraint_entities(context_keywords)

            # 3) Read latest context summary from blackboard (optional).
            summary = self.blackboard.get_artifact(task_id, "latest_summary") or {}
            context_summary = summary.get("text", "")

            # 4) Build payload for expert service.
            payload: Dict[str, Any] = {
                "prompt": f"Role: {self.role}\nContext: {context_summary}\nTask: {instruction}",
                "soft_constraints": forbidden_phrases,
                "max_tokens": 256,
            }

            # 5) Call expert (if available).
            if not self.code_expert:
                result = {
                    "status": "error",
                    "message": "CodeExpert unavailable",
                    "output": "",
                }
            else:
                # Ray Serve handle is async; we await the result.
                ref = await self.code_expert.remote(payload)
                result = await ref
                if result.get("status") != "success":
                    result.setdefault("output", "")

            # 6) Write output back to blackboard.
            self.blackboard.publish_artifact(task_id, f"output_{self.agent_id}", {"text": result.get("output", "")})

            return result

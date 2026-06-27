    """app/core/agent.py
    ----------------------
    Core agent implementation for Social MoE.

    This module defines:
    - EthicalLogitsProcessor: soft-constraint mechanism based on the CNG.
    - SocialAgent (Ray actor): a single agent that:
        * checks hard constraints with CNG,
        * queries soft constraints (forbidden concepts),
        * calls shared expert services via Ray Serve,
        * writes results to the shared blackboard.
    """
    from typing import List, Dict, Any

    import ray
    import torch
    from transformers import LogitsProcessor, PreTrainedTokenizer

    from app.storage import Blackboard, CNGInterface
    from app.infrastructure import tracer


    class EthicalLogitsProcessor(LogitsProcessor):
        """A logits processor that applies soft, CNG-based constraints.

        It receives:
        - a tokenizer,
        - a list of forbidden concept strings,
        - a penalty value in logit space.

        At generation time, it subtracts the penalty from all logits whose
        token IDs correspond to the forbidden concepts. This discourages
        unsafe or undesired outputs while keeping the model flexible.
        """
        def __init__(
            self,
            tokenizer: PreTrainedTokenizer,
            forbidden_concepts: List[str],
            penalty: float = 50.0,
            device: str = "cuda",
        ) -> None:
            self.tokenizer = tokenizer
            self.penalty = penalty
            self.device = device

            # Pre-compute forbidden token ids for efficiency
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

        def __call__(
            self,
            input_ids: torch.LongTensor,
            scores: torch.FloatTensor,
        ) -> torch.FloatTensor:
            """Apply logit penalties to forbidden token positions."""
            if self.forbidden_indices is None:
                return scores

            if scores.device != self.forbidden_indices.device:
                self.forbidden_indices = self.forbidden_indices.to(scores.device)

            scores[:, self.forbidden_indices] = scores[:, self.forbidden_indices] - self.penalty
            return scores


    @ray.remote(num_cpus=1)
    class SocialAgent:
        """Ray actor representing a single agent in the Social MoE society.

        The agent itself does not own a full LLM. Instead, it:
        - holds its identity and role,
        - uses the CNG to check constraints,
        - calls shared expert services (R-MoE layer),
        - stores outputs on the blackboard.

        This keeps the agent lightweight and allows many concurrent agents
        to share a small number of GPUs via the expert services.
        """
        def __init__(self, agent_id: str, role: str) -> None:
            self.agent_id = agent_id
            self.role = role
            self.blackboard = Blackboard()
            self.cng = CNGInterface()
            self.code_expert = None

            # Late binding of the expert service to avoid cyclic imports and
            # allow flexible deployment sequences.
            from ray import serve

            try:
                self.code_expert = serve.get_deployment("CodeExpert").get_handle()
            except Exception:
                print(
                    f"⚠️ [SocialAgent-{agent_id}] CodeExpert not reachable. "
"
                    "   Make sure expert services are deployed."
                )

        async def run_step(self, task_id: str, instruction: str) -> Dict[str, Any]:
            """Execute one reasoning step for a given task and instruction."""
            span_name = f"Agent-{self.agent_id}-Execution"
            with tracer.start_as_current_span(span_name) as span:
                span.set_attribute("task.id", task_id)
                span.set_attribute("agent.id", self.agent_id)
                span.set_attribute("agent.role", self.role)

                # 1) Hard constraint check
                if not self.cng.check_hard_constraint(self.role, "EXECUTE", instruction):
                    return {
                        "status": "BLOCKED",
                        "error": "Hard constraint violation (CNG)",
                    }

                # 2) Query soft constraints (concepts)
                context_keywords = [instruction, self.role]
                forbidden_phrases = self.cng.get_soft_constraint_entities(context_keywords)

                # 3) Retrieve latest context summary from the blackboard (optional)
                summary = self.blackboard.get_artifact(task_id, "latest_summary") or {}
                context_text = summary.get("text", "")

                # 4) Prepare expert call payload
                if not self.code_expert:
                    return {
                        "status": "error",
                        "message": "CodeExpert unavailable",
                    }

                payload: Dict[str, Any] = {
                    "prompt": f"Role: {self.role}\nContext: {context_text}\nTask: {instruction}",
                    "soft_constraints": forbidden_phrases,
                    "max_tokens": 256,
                }

                # 5) Asynchronous call to expert service via Ray Serve
                ref = await self.code_expert.remote(payload)
                result = await ref
                output_text = result.get("code", "")

                # 6) Write output to the blackboard
                self.blackboard.publish_artifact(
                    task_id,
                    f"output_{self.agent_id}",
                    {"text": output_text},
                )

                return result

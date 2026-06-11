"""app/core/agent.py
----------------------
Core agent implementation for Social MoE.

Defines:
- EthicalLogitsProcessor: soft-constraint logits processor for generation.
- SocialAgent (Ray actor): lightweight agent that calls expert services.
- SocialMoEAgent: full agent with R-MoE routing, Bayesian ToM, and CNG.
"""
from __future__ import annotations

import uuid
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class AgentRole(Enum):
    PLANNER = "planning"
    DEBATE = "debate"
    CODE = "code"
    MULTIMODAL = "multimodal"


class TaskStage(Enum):
    ANALYSIS = "analysis"
    SYNTHESIS = "synthesis"
    VALIDATION = "validation"
    ACTION = "action"


class Modality(Enum):
    TEXT = "text"
    CODE = "code"
    IMAGE = "image"
    TABLE = "table"


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class ContextualEmbedding:
    role: AgentRole
    stage: TaskStage
    modality: Modality

    def to_dict(self) -> dict:
        return {
            "role": self.role.value,
            "stage": self.stage.value,
            "modality": self.modality.value,
        }


@dataclass
class BeliefState:
    agent_id: str
    goals: Dict[str, float] = field(default_factory=dict)
    competence: float = 0.5
    trustworthiness: float = 0.5
    focus_of_attention: Optional[str] = None
    updated_at: datetime = field(default_factory=datetime.utcnow)

    def update(self, evidence: Dict[str, Any]):
        if "demonstrated_competence" in evidence:
            self.competence = min(1.0, self.competence + 0.1)
        if "deception_detected" in evidence:
            self.trustworthiness = max(0.0, self.trustworthiness - 0.2)
        self.updated_at = datetime.utcnow()


@dataclass
class NormViolation:
    agent_id: str
    norm_type: str
    severity: str
    description: str
    timestamp: datetime = field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# Constitutional Norm Graph
# ---------------------------------------------------------------------------

class ConstitutionalNormGraph:
    def __init__(self, norms: Optional[Dict[str, Dict[str, Any]]] = None):
        self.norms: Dict[str, Dict[str, Any]] = norms if norms is not None else {
            "data_privacy": {
                "type": "hard",
                "description": "Never expose private user data",
                "penalty": float("inf"),
            },
            "fair_communication": {
                "type": "soft",
                "description": "All agents get fair access to communication channels",
                "penalty": 0.1,
            },
            "role_adherence": {
                "type": "soft",
                "description": "Stay within your defined role",
                "penalty": 0.05,
            },
            "truthfulness": {
                "type": "soft",
                "description": "Communicate truthfully",
                "penalty": 0.15,
            },
        }
        self.violations: List[NormViolation] = []

    def check_action(self, action: str, context: str = "") -> Dict[str, Any]:
        """Check action against norms. Returns a result dict (never raises)."""
        result = {"allowed": True, "penalty": 1.0, "violations": []}

        action_lower = action.lower()

        # Hard constraint: private data
        if "private_data" in action_lower or "private_key" in action_lower:
            v = NormViolation(
                agent_id=str(context),
                norm_type="data_privacy",
                severity="hard",
                description=f"Attempted to access private data: {action[:50]}",
            )
            self.violations.append(v)
            result["allowed"] = False
            result["penalty"] = float("inf")
            result["violations"].append(v)
            return result

        for norm_type, norm_def in self.norms.items():
            if norm_type == "data_privacy":
                continue
            if norm_type in action_lower:
                result["penalty"] *= 1 - norm_def.get("penalty", 0)
                v = NormViolation(
                    agent_id=str(context),
                    norm_type=norm_type,
                    severity="soft",
                    description=f"Norm {norm_type} violation in action",
                )
                self.violations.append(v)
                result["violations"].append(v)

        return result

    def get_violations(self, agent_id: str) -> List[NormViolation]:
        return [v for v in self.violations if v.agent_id == agent_id]


# ---------------------------------------------------------------------------
# Role-Sliced Mixture of Experts
# ---------------------------------------------------------------------------

class RoleSlicedMixtureOfExperts:
    def __init__(self, num_experts: int = 4):
        self.num_experts = num_experts
        self.expert_weights = {
            role.value: np.random.dirichlet(np.ones(num_experts))
            for role in AgentRole
        }

    def route(self, context: ContextualEmbedding, input_data: Any = None) -> List[float]:
        role_val = context.role.value if isinstance(context.role, AgentRole) else context.role
        stage_val = context.stage.value if isinstance(context.stage, TaskStage) else context.stage
        modality_val = context.modality.value if isinstance(context.modality, Modality) else context.modality

        base = self.expert_weights.get(role_val, np.ones(self.num_experts) / self.num_experts)

        stage_mult = {
            "analysis":   np.array([1.2, 0.9, 0.8, 1.1]),
            "synthesis":  np.array([0.9, 1.3, 1.0, 0.8]),
            "validation": np.array([1.1, 1.0, 1.4, 0.9]),
            "action":     np.array([0.8, 0.7, 0.9, 1.5]),
        }.get(stage_val, np.ones(self.num_experts))

        mod_mult = {
            "text":  np.array([1.2, 1.1, 0.8, 0.9]),
            "code":  np.array([0.9, 0.8, 1.5, 1.0]),
            "image": np.array([0.7, 0.9, 0.8, 1.5]),
            "table": np.array([1.4, 0.7, 0.9, 1.0]),
        }.get(modality_val, np.ones(self.num_experts))

        combined = base * stage_mult * mod_mult
        alphas = np.exp(combined) / np.sum(np.exp(combined))
        return alphas.tolist()


# ---------------------------------------------------------------------------
# Main Social-MoE Agent
# ---------------------------------------------------------------------------

class SocialMoEAgent:
    """Full Social-MoE agent: R-MoE routing + Bayesian ToM + CNG."""

    def __init__(
        self,
        agent_id: Optional[str] = None,
        role: AgentRole = AgentRole.PLANNER,
        num_experts: int = 4,
    ):
        self.agent_id = agent_id or str(uuid.uuid4())
        self.role = role
        self.stage = TaskStage.ANALYSIS

        self.beliefs: Dict[str, BeliefState] = {}
        self.norm_graph = ConstitutionalNormGraph()
        self.moe = RoleSlicedMixtureOfExperts(num_experts=num_experts)

        self.message_history: List[Dict] = []
        self.action_history: List[Dict] = []
        self.communications: List[Dict] = []
        self.norm_violations: List[Dict] = []

    def observe_message(self, from_id: str, message: str, metadata: Dict = None):
        if from_id not in self.beliefs:
            self.beliefs[from_id] = BeliefState(agent_id=from_id)
        self.beliefs[from_id].update({"message_length": len(message)})
        self.message_history.append({
            "sender": from_id,
            "message": message,
            "timestamp": datetime.utcnow().isoformat(),
        })

    def reason(self, task: Any, stage: TaskStage = None, modality: Modality = Modality.TEXT) -> Dict[str, Any]:
        if stage:
            self.stage = stage

        context = ContextualEmbedding(role=self.role, stage=self.stage, modality=modality)
        expert_weights = self.moe.route(context)

        task_str = str(task)
        norm_result = self.norm_graph.check_action(task_str, context=self.agent_id)

        action = {
            "task": task,
            "stage": self.stage.value,
            "expert_routing": {f"expert_{i}": float(w) for i, w in enumerate(expert_weights)},
            "selected_partners": [b.agent_id for b in self._select_partners(top_k=3)],
            "norm_compliant": norm_result["allowed"],
            "norm_penalty": float(norm_result["penalty"]),
        }

        if not norm_result["allowed"]:
            logger.warning(f"Agent {self.agent_id} action violates hard constraint")
            return {"error": "Action violates constitutional norms"}

        self.action_history.append({**action, "timestamp": datetime.utcnow().isoformat()})
        return action

    def _select_partners(self, top_k: int = 3) -> List[BeliefState]:
        beliefs = sorted(
            self.beliefs.values(),
            key=lambda b: b.competence * b.trustworthiness,
            reverse=True,
        )
        return beliefs[:top_k]

    def communicate(self, to_id: str, message: str, message_type: str = "general") -> Dict[str, Any]:
        record = {
            "sender": self.agent_id,
            "to_id": to_id,
            "message": message,
            "type": message_type,
            "timestamp": datetime.utcnow().isoformat(),
            "token_count": len(message.split()),
        }
        self.communications.append(record)
        self.message_history.append(record)
        return record

    def get_state_summary(self) -> Dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "role": self.role.value,
            "stage": self.stage.value,
            "active_beliefs": len(self.beliefs),
            "messages_sent": len(self.communications),
            "actions_taken": len(self.action_history),
            "norm_violations": len(self.norm_violations),
        }


# ---------------------------------------------------------------------------
# EthicalLogitsProcessor  (used by app/services/experts.py)
# ---------------------------------------------------------------------------

try:
    import torch
    from transformers import LogitsProcessor, PreTrainedTokenizer

    class EthicalLogitsProcessor(LogitsProcessor):
        """Soft CNG-based constraint: penalise forbidden concept tokens at generation time."""

        def __init__(
            self,
            tokenizer: "PreTrainedTokenizer",
            forbidden_concepts: List[str],
            penalty: float = 50.0,
            device: str = "cpu",
        ) -> None:
            self.penalty = penalty
            self.device = device
            self.forbidden_token_ids: set = set()
            for concept in forbidden_concepts:
                for enc in (concept, " " + concept):
                    for tid in tokenizer.encode(enc, add_special_tokens=False):
                        self.forbidden_token_ids.add(tid)
            self.forbidden_indices = (
                torch.tensor(list(self.forbidden_token_ids), dtype=torch.long, device=device)
                if self.forbidden_token_ids else None
            )

        def __call__(self, input_ids: "torch.LongTensor", scores: "torch.FloatTensor") -> "torch.FloatTensor":
            if self.forbidden_indices is None:
                return scores
            if scores.device != self.forbidden_indices.device:
                self.forbidden_indices = self.forbidden_indices.to(scores.device)
            scores[:, self.forbidden_indices] -= self.penalty
            return scores

except ImportError:
    # torch/transformers not installed in this environment; stub so imports don't fail
    class EthicalLogitsProcessor:  # type: ignore
        def __init__(self, *args, **kwargs):
            pass
        def __call__(self, input_ids, scores):
            return scores


# ---------------------------------------------------------------------------
# SocialAgent Ray actor  (used by app/core/workflow.py)
# ---------------------------------------------------------------------------

try:
    import ray
    from app.storage import Blackboard, CNGInterface
    from app.infrastructure import tracer as _infra_tracer

    @ray.remote(num_cpus=1)
    class SocialAgent:
        """Lightweight Ray actor that delegates generation to expert services."""

        def __init__(self, agent_id: str, role: str) -> None:
            self.agent_id = agent_id
            self.role = role
            self.blackboard = Blackboard()
            self.cng = CNGInterface()
            self.code_expert = None
            try:
                from ray import serve
                self.code_expert = serve.get_deployment("CodeExpert").get_handle()
            except Exception as exc:
                print(f"⚠️ [SocialAgent-{agent_id}] CodeExpert not reachable: {exc}")

        async def run_step(self, task_id: str, instruction: str) -> Dict[str, Any]:
            with _infra_tracer.start_as_current_span(f"Agent-{self.agent_id}-Execution") as span:
                span.set_attribute("task.id", task_id)
                span.set_attribute("agent.id", self.agent_id)
                span.set_attribute("agent.role", self.role)

                if not self.cng.check_hard_constraint(self.role, "EXECUTE", instruction):
                    return {"status": "BLOCKED", "error": "Hard constraint violation (CNG)"}

                forbidden = self.cng.get_soft_constraint_entities([instruction, self.role])
                summary = self.blackboard.get_artifact(task_id, "latest_summary") or {}
                context_text = summary.get("text", "")

                if not self.code_expert:
                    return {"status": "error", "message": "CodeExpert unavailable"}

                payload = {
                    "prompt": f"Role: {self.role}\nContext: {context_text}\nTask: {instruction}",
                    "soft_constraints": forbidden,
                    "max_tokens": 256,
                }
                ref = await self.code_expert.remote(payload)
                result = await ref
                output_text = result.get("code", "")
                self.blackboard.publish_artifact(task_id, f"output_{self.agent_id}", {"text": output_text})
                return result

except ImportError:
    # ray not installed; stub so other imports don't fail
    class SocialAgent:  # type: ignore
        def __init__(self, agent_id: str, role: str) -> None:
            self.agent_id = agent_id
            self.role = role

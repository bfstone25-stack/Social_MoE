"""app/core/router.py
----------------------
Role-Sliced Mixture-of-Experts (R-MoE) Gating Network.

Paper Section 2.3: Contextual Embeddings and Gating Network.

The gating network receives three embeddings:
  - e_r  : role embedding (who is the agent?)
  - e_s  : stage embedding (what pipeline stage?)
  - e_m  : modality embedding (text / code / vision / plan?)

These are concatenated and fed through a lightweight MLP that produces
a probability distribution over K experts (softmax). During inference
only the top-1 (or top-2) expert is activated (sparse routing).

This file implements both:
  1. RMoERouter  – the learnable gating network (nn.Module),
  2. ExpertRouter – stateless helper that maps a context dict to an expert name.
"""
from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F
from typing import Dict, List, Tuple


# ── Expert registry ────────────────────────────────────────────────────────────

EXPERT_NAMES: List[str] = [
    "CodeExpert",       # software implementation, CI/CD generation
    "PlannerExpert",    # PRD drafting, task decomposition
    "CriticExpert",     # reviewing, verification, contradiction detection
    "NormExpert",       # constitutional norm reasoning, ethics decisions
    "VisionExpert",     # image/video understanding (multimodal)
    "CoordExpert",      # multi-agent coordination, negotiation
]

NUM_EXPERTS: int = len(EXPERT_NAMES)

# Roles recognised by the system
ROLES: List[str] = ["Architect", "Engineer", "QA", "Security", "Coordinator", "Critic"]
STAGES: List[str] = ["plan", "design", "implement", "review", "test", "deploy"]
MODALITIES: List[str] = ["text", "code", "vision", "structured"]


def _onehot(idx: int, size: int, device: torch.device) -> torch.Tensor:
    v = torch.zeros(size, device=device)
    v[idx] = 1.0
    return v


class RMoERouter(nn.Module):
    """Learnable gating network for R-MoE expert selection.

    Architecture
    ------------
    input  : [e_r ‖ e_s ‖ e_m]  shape (batch, role_dim + stage_dim + modal_dim)
    hidden : Linear → LayerNorm → GELU → Dropout
    output : softmax over NUM_EXPERTS

    The top-k routing mask is applied during forward; k=1 by default (sparse).
    """

    def __init__(
        self,
        role_dim: int = len(ROLES),
        stage_dim: int = len(STAGES),
        modal_dim: int = len(MODALITIES),
        hidden_dim: int = 64,
        num_experts: int = NUM_EXPERTS,
        top_k: int = 1,
        dropout: float = 0.1,
    ) -> None:
        super().__init__()
        self.top_k = top_k
        self.num_experts = num_experts

        input_dim = role_dim + stage_dim + modal_dim
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, num_experts),
        )

    def forward(
        self, role_emb: torch.Tensor, stage_emb: torch.Tensor, modal_emb: torch.Tensor
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """Return (routing_weights, expert_indices).

        Parameters
        ----------
        role_emb, stage_emb, modal_emb : Tensor of shape (batch, *)

        Returns
        -------
        weights : Tensor (batch, top_k) — normalised routing weights
        indices : Tensor (batch, top_k) — selected expert indices
        """
        x = torch.cat([role_emb, stage_emb, modal_emb], dim=-1)
        logits = self.net(x)                          # (batch, num_experts)
        probs = F.softmax(logits, dim=-1)             # (batch, num_experts)
        weights, indices = probs.topk(self.top_k, dim=-1)   # sparse top-k
        # Re-normalise selected weights so they sum to 1
        weights = weights / weights.sum(dim=-1, keepdim=True)
        return weights, indices


class ExpertRouter:
    """Stateless rule-based router used when the learnable router is not trained.

    Provides a deterministic mapping:  (role, stage, modality) → expert_name.

    This mirrors the intuition described in the paper without requiring
    gradient descent – useful for the cold-start phase.
    """

    # Priority routing table: (role_pattern, stage_pattern) → expert
    _RULES: List[Tuple[str, str, str]] = [
        ("Engineer",    "implement",  "CodeExpert"),
        ("Engineer",    "deploy",     "CodeExpert"),
        ("Architect",   "plan",       "PlannerExpert"),
        ("Architect",   "design",     "PlannerExpert"),
        ("QA",          "test",       "CriticExpert"),
        ("Critic",      "*",          "CriticExpert"),
        ("Security",    "*",          "NormExpert"),
        ("Coordinator", "*",          "CoordExpert"),
        ("*",           "*",          "CodeExpert"),    # fallback
    ]

    @classmethod
    def route(cls, role: str, stage: str, modality: str = "text") -> str:
        """Return the name of the most appropriate expert."""
        if modality == "vision":
            return "VisionExpert"
        for r_pat, s_pat, expert in cls._RULES:
            r_match = r_pat == "*" or r_pat == role
            s_match = s_pat == "*" or s_pat == stage
            if r_match and s_match:
                return expert
        return "CodeExpert"

    @classmethod
    def embed_context(
        cls,
        role: str,
        stage: str,
        modality: str,
        device: torch.device = torch.device("cpu"),
    ) -> Dict[str, torch.Tensor]:
        """Return one-hot embedding tensors for a given context (unsqueezed for batch=1)."""
        r_idx = ROLES.index(role)    if role    in ROLES    else 0
        s_idx = STAGES.index(stage)  if stage   in STAGES   else 0
        m_idx = MODALITIES.index(modality) if modality in MODALITIES else 0

        return {
            "role_emb":  _onehot(r_idx, len(ROLES),      device).unsqueeze(0),
            "stage_emb": _onehot(s_idx, len(STAGES),     device).unsqueeze(0),
            "modal_emb": _onehot(m_idx, len(MODALITIES), device).unsqueeze(0),
        }

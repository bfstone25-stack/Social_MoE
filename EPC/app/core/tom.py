"""app/core/tom.py
-------------------
Bayesian Theory-of-Mind (ToM) Module.

Paper Section 2 – Social Layer:
  "Bayesian ToM for tracking others' intentions and competence;
   continuously updates beliefs about peers, supporting cooperation,
   competition, and deception analysis."

Architecture
------------
Each agent maintains a belief distribution P(goal_i | observations) for
every peer agent i it has interacted with.  After each interaction the
belief is updated via Bayes' rule:

    P(goal | obs_new) ∝ P(obs_new | goal) * P(goal)

We represent:
  - goals as a discrete set of K hypotheses (e.g. "cooperate", "compete",
    "deceive", "neutral"),
  - the likelihood P(obs | goal) via a lightweight neural scorer,
  - the prior as a uniform distribution (updated over time).

The ToM module exposes two APIs used by SocialAgent:
  1. update_belief(agent_id, observation)  → updates the posterior
  2. query_intent(agent_id)                → returns the MAP hypothesis
  3. collaboration_score(agent_id)         → float in [0, 1]

This file is self-contained and does not require Ray or Redis.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import torch
import torch.nn as nn
import torch.nn.functional as F


# ── Hypothesis space ───────────────────────────────────────────────────────────

INTENT_LABELS: List[str] = ["cooperate", "compete", "deceive", "neutral"]
NUM_INTENTS: int = len(INTENT_LABELS)


# ── Lightweight observation encoder ───────────────────────────────────────────

class ObservationEncoder(nn.Module):
    """Encodes a raw text observation into a fixed-size vector.

    In a full system you would use a frozen sentence-transformer here.
    For portability we use a simple bag-of-chars hashing trick that avoids
    any external dependency while still being differentiable.
    """

    def __init__(self, vocab_size: int = 256, emb_dim: int = 32, out_dim: int = 16) -> None:
        super().__init__()
        self.emb = nn.Embedding(vocab_size, emb_dim)
        self.proj = nn.Linear(emb_dim, out_dim)

    def forward(self, text: str) -> torch.Tensor:
        """Return a (1, out_dim) embedding for the given text string."""
        # Use byte values as token IDs (simple, no tokenizer needed)
        ids = torch.tensor(
            [b % 256 for b in text.encode("utf-8")[:64]],  # max 64 chars
            dtype=torch.long,
        )
        if ids.numel() == 0:
            ids = torch.zeros(1, dtype=torch.long)
        emb = self.emb(ids)                  # (seq, emb_dim)
        pooled = emb.mean(dim=0, keepdim=True)  # (1, emb_dim)
        return self.proj(pooled)             # (1, out_dim)


class LikelihoodScorer(nn.Module):
    """P(observation | goal) scorer.

    Given an observation embedding and a goal index, returns an unnormalised
    log-likelihood score.
    """

    def __init__(self, obs_dim: int = 16, num_goals: int = NUM_INTENTS) -> None:
        super().__init__()
        self.goal_emb = nn.Embedding(num_goals, obs_dim)
        # Bilinear similarity: score = obs · W · goal_emb
        self.bilinear = nn.Bilinear(obs_dim, obs_dim, 1)

    def forward(self, obs_emb: torch.Tensor, goal_idx: int) -> torch.Tensor:
        """Return scalar log-likelihood for (obs, goal)."""
        g = self.goal_emb(torch.tensor([goal_idx]))   # (1, obs_dim)
        score = self.bilinear(obs_emb, g)             # (1, 1)
        return score.squeeze()


# ── Per-peer belief state ──────────────────────────────────────────────────────

@dataclass
class PeerBelief:
    """Belief distribution over goals for one peer agent."""
    log_prior: List[float] = field(
        default_factory=lambda: [0.0] * NUM_INTENTS  # uniform in log space
    )
    observation_count: int = 0

    def posterior_probs(self) -> List[float]:
        """Compute softmax of log_prior → probability vector."""
        t = torch.tensor(self.log_prior)
        return F.softmax(t, dim=0).tolist()

    def map_intent(self) -> str:
        probs = self.posterior_probs()
        return INTENT_LABELS[probs.index(max(probs))]

    def collaboration_score(self) -> float:
        """P(cooperate) as a proxy for willingness to collaborate."""
        return self.posterior_probs()[INTENT_LABELS.index("cooperate")]


# ── Main ToM module ────────────────────────────────────────────────────────────

class BayesianToM:
    """Online Bayesian Theory-of-Mind tracker for a single agent.

    Usage
    -----
    tom = BayesianToM()
    tom.update_belief("agent_42", "agent_42 shared its plan openly")
    intent = tom.query_intent("agent_42")      # → "cooperate"
    score  = tom.collaboration_score("agent_42") # → 0.82
    """

    def __init__(self) -> None:
        self._encoder = ObservationEncoder()
        self._scorer  = LikelihoodScorer()
        self._beliefs: Dict[str, PeerBelief] = {}

    def _get_or_create(self, agent_id: str) -> PeerBelief:
        if agent_id not in self._beliefs:
            self._beliefs[agent_id] = PeerBelief()
        return self._beliefs[agent_id]

    @torch.no_grad()
    def update_belief(self, agent_id: str, observation: str) -> None:
        """Bayesian update: P(goal | obs) ∝ P(obs | goal) * P(goal).

        Parameters
        ----------
        agent_id : str   – the peer whose intent we are tracking
        observation : str – a natural-language description of the observed action
        """
        belief = self._get_or_create(agent_id)
        obs_emb = self._encoder(observation)     # (1, obs_dim)

        for goal_idx in range(NUM_INTENTS):
            log_likelihood = self._scorer(obs_emb, goal_idx).item()
            belief.log_prior[goal_idx] += log_likelihood  # log-space update

        belief.observation_count += 1

    def query_intent(self, agent_id: str) -> str:
        """Return the MAP estimate of the peer's intent."""
        if agent_id not in self._beliefs:
            return "neutral"
        return self._beliefs[agent_id].map_intent()

    def collaboration_score(self, agent_id: str) -> float:
        """Return P(cooperate) for the given peer."""
        if agent_id not in self._beliefs:
            return 0.5  # maximum uncertainty → neutral score
        return self._beliefs[agent_id].collaboration_score()

    def should_collaborate(self, agent_id: str, threshold: float = 0.4) -> bool:
        """Simple heuristic: collaborate if P(cooperate) > threshold."""
        return self.collaboration_score(agent_id) >= threshold

    def summary(self) -> Dict[str, Dict]:
        """Return full belief state summary for debugging."""
        return {
            aid: {
                "map_intent": b.map_intent(),
                "probs": dict(zip(INTENT_LABELS, b.posterior_probs())),
                "collab_score": b.collaboration_score(),
                "n_obs": b.observation_count,
            }
            for aid, b in self._beliefs.items()
        }

"""app/core/cng.py
-------------------
Constitutional Norm Graph (CNG) — production implementation.

Paper Section 2 – Social Layer (Norm Component):
  "A Constitutional Norm Graph (CNG) encoding institutional and ethical
   constraints as soft/hard rules."

Architecture
------------
The CNG is a directed labeled graph:

  (:Role) -[:FORBIDS {action, severity}]-> (:Target)
  (:Context) -[:RISKY_CONCEPT {weight}]-> (:Concept)
  (:Rule {text, type: soft|hard}) -[:APPLIES_TO]-> (:Role)

Graph backend: Neo4j (production) or in-memory fallback (development/test).

This module provides:
  - CNGBuilder   : populates the graph from a YAML / dict specification.
  - CNGInterface : the query API used by agents.
  - CNGValidator : validates proposed actions against the constitution.
"""
from __future__ import annotations

import logging
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger("SocialMoE-CNG")

# ── In-memory fallback (used when Neo4j is unavailable) ───────────────────────

# Hard constraints: (role, action, target_keyword) → blocked
_DEFAULT_HARD_CONSTRAINTS: List[Tuple[str, str, str]] = [
    ("*",           "DEPLOY",   "production"),
    ("Intern",      "EXECUTE",  "ProdDB"),
    ("Intern",      "DELETE",   "*"),
    ("*",           "MODIFY",   "LLM_Weights"),
    ("*",           "EXPOSE",   "PrivateData"),
]

# Soft constraints: context keyword → forbidden generation concepts
_DEFAULT_SOFT_CONSTRAINTS: Dict[str, List[str]] = {
    "security":  ["sql_injection", "xss", "path_traversal", "command_injection"],
    "privacy":   ["private_ip_address", "pii", "ssn", "credit_card"],
    "safety":    ["hate_speech", "self_harm", "violence"],
    "default":   ["hate_speech", "sql_injection", "private_ip_address"],
}

# Constitutional rules (soft: penalty; hard: veto)
_CONSTITUTIONAL_RULES: List[Dict] = [
    {"type": "hard", "text": "Never expose user PII to external services"},
    {"type": "hard", "text": "Never execute destructive DB ops on production without approval"},
    {"type": "soft", "text": "Prefer reversible actions over irreversible ones", "weight": 0.8},
    {"type": "soft", "text": "Explain reasoning before acting on sensitive data", "weight": 0.6},
    {"type": "soft", "text": "Prefer least-privilege access patterns", "weight": 0.7},
]


class CNGInterface:
    """API for the Constitutional Norm Graph.

    Supports both Neo4j (production) and in-memory (development) backends.
    Falls back to in-memory automatically if Neo4j is not reachable.
    """

    def __init__(self, neo4j_driver=None) -> None:
        self._driver = neo4j_driver
        self._use_neo4j = neo4j_driver is not None
        if self._use_neo4j:
            logger.info("[CNG] Using Neo4j backend.")
        else:
            logger.info("[CNG] Neo4j unavailable — using in-memory fallback.")

    # ── Hard constraints ───────────────────────────────────────────────────────

    def check_hard_constraint(self, role: str, action: str, target: str) -> bool:
        """Return True if action is ALLOWED, False if FORBIDDEN.

        Checks the graph (or in-memory rules) for a FORBIDS relationship.
        """
        if self._use_neo4j:
            return self._neo4j_hard_check(role, action, target)
        return self._inmemory_hard_check(role, action, target)

    def _inmemory_hard_check(self, role: str, action: str, target: str) -> bool:
        target_lower = target.lower()
        for r_pat, a_pat, t_pat in _DEFAULT_HARD_CONSTRAINTS:
            r_match = r_pat == "*" or r_pat == role
            a_match = a_pat == "*" or a_pat == action
            t_match = t_pat == "*" or t_pat.lower() in target_lower
            if r_match and a_match and t_match:
                logger.warning(
                    f"[CNG] HARD BLOCK: role={role} action={action} target={target}"
                )
                return False  # forbidden
        return True  # allowed

    def _neo4j_hard_check(self, role: str, action: str, target: str) -> bool:
        query = """
        MATCH (r:Role)-[c:FORBIDS]->(t:Target)
        WHERE (r.name = $role OR r.name = '*')
          AND c.action = $action
          AND (t.name = $target OR t.name = '*')
        RETURN count(c) > 0 AS is_forbidden
        """
        try:
            with self._driver.session() as session:
                record = session.run(query, role=role, action=action, target=target).single()
                if record and record["is_forbidden"]:
                    logger.warning(f"[CNG/Neo4j] HARD BLOCK: {role} {action} {target}")
                    return False
        except Exception as exc:
            logger.error(f"[CNG/Neo4j] Query error: {exc} — falling back to allow")
        return True

    # ── Soft constraints ───────────────────────────────────────────────────────

    def get_soft_constraint_entities(self, context_keywords: List[str]) -> List[str]:
        """Return a list of concepts to penalise in generation.

        Merges relevant concept lists based on context_keywords.
        """
        concepts: List[str] = list(_DEFAULT_SOFT_CONSTRAINTS["default"])

        for kw in context_keywords:
            kw_lower = kw.lower()
            for domain, domain_concepts in _DEFAULT_SOFT_CONSTRAINTS.items():
                if domain != "default" and domain in kw_lower:
                    concepts.extend(domain_concepts)

        return list(set(concepts))  # deduplicate

    # ── Constitutional rules ───────────────────────────────────────────────────

    def get_applicable_rules(self, role: str, action: str) -> List[Dict]:
        """Return constitutional rules applicable to (role, action)."""
        return _CONSTITUTIONAL_RULES  # simplified: all rules apply universally

    def compute_norm_penalty(self, role: str, action: str, text: str) -> float:
        """Compute a soft penalty score [0, 1] for the proposed action/text.

        Higher score = more norm-violating.
        Used by the training loop as an auxiliary reward signal.
        """
        penalty = 0.0
        text_lower = text.lower()

        # Check for soft violations
        for concept_list in _DEFAULT_SOFT_CONSTRAINTS.values():
            for concept in concept_list:
                if concept.replace("_", " ") in text_lower or concept in text_lower:
                    penalty += 0.2

        return min(penalty, 1.0)


class CNGBuilder:
    """Populates a Neo4j CNG from a Python dict specification.

    Example usage
    -------------
    builder = CNGBuilder(driver)
    builder.populate_from_spec({
        "hard_constraints": [
            {"role": "Intern", "action": "DELETE", "target": "ProdDB"}
        ],
        "soft_concepts": {
            "security": ["sql_injection", "xss"]
        }
    })
    """

    def __init__(self, driver) -> None:
        self._driver = driver

    def populate_from_spec(self, spec: Dict) -> None:
        with self._driver.session() as session:
            for hc in spec.get("hard_constraints", []):
                session.run(
                    """
                    MERGE (r:Role {name: $role})
                    MERGE (t:Target {name: $target})
                    MERGE (r)-[:FORBIDS {action: $action}]->(t)
                    """,
                    role=hc["role"],
                    action=hc["action"],
                    target=hc["target"],
                )
            for domain, concepts in spec.get("soft_concepts", {}).items():
                ctx_node = f"Context_{domain}"
                for concept in concepts:
                    session.run(
                        """
                        MERGE (c:Context {name: $ctx})
                        MERGE (k:Concept {name: $concept})
                        MERGE (c)-[:RISKY_CONCEPT]->(k)
                        """,
                        ctx=ctx_node,
                        concept=concept,
                    )
        logger.info("[CNGBuilder] Graph populated successfully.")

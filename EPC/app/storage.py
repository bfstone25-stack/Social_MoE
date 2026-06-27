"""app/storage.py
-------------------
Storage abstractions for Social MoE:

- Blackboard: Redis-backed shared blackboard / Dec-Bus layer.
- CNGInterface: Neo4j-backed Constitutional Norm Graph access.

These classes hide details of Redis / Neo4j and provide a small,
focused API to the rest of the system.
"""
import json
from typing import Dict, List, Any

import redis
from neo4j import GraphDatabase

from app.config import SystemConfig


class Blackboard:
    """Redis-based shared blackboard for artifacts and state.

    Artifacts are stored under keys of the form:
        task:{task_id}:{name}

    Typical usage:
        bb = Blackboard()
        bb.publish_artifact("task123", "prd", {"text": "..."})
        data = bb.get_artifact("task123", "prd")
    """
    def __init__(self) -> None:
        self.client = redis.Redis(
            host=SystemConfig.redis.host,
            port=SystemConfig.redis.port,
            password=SystemConfig.redis.password,
            decode_responses=True,
        )

    def publish_artifact(self, task_id: str, key: str, data: Dict[str, Any]) -> None:
        """Publish or overwrite an artifact for a given task.

        A TTL is applied so that stale artifacts do not accumulate forever.
        In a production system you might add logging and metrics here.
        """
        full_key = f"task:{task_id}:{key}"
        payload = json.dumps(data)
        self.client.set(
            full_key,
            payload,
            ex=SystemConfig.redis.default_ttl_seconds,
        )

    def get_artifact(self, task_id: str, key: str) -> Dict[str, Any]:
        """Retrieve an artifact; return an empty dict if not found or invalid."""
        full_key = f"task:{task_id}:{key}"
        raw = self.client.get(full_key)
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}


class CNGInterface:
    """Interface to the Constitutional Norm Graph (CNG) stored in Neo4j.

    Responsibilities:
    - Check hard constraints (block actions that violate explicit rules);
    - Return concept names for soft constraints (to be used by a logits processor).
    """
    def __init__(self) -> None:
        self.driver = GraphDatabase.driver(
            SystemConfig.neo4j.uri,
            auth=(SystemConfig.neo4j.user, SystemConfig.neo4j.password),
        )

    def check_hard_constraint(self, role: str, action: str, target: str) -> bool:
        """Return True if the (role, action, target) is allowed.

        If the Neo4j query fails, this function fails open (returns True),
        so the system continues running. In a security-critical deployment
        you may prefer failing closed (return False) instead.
        """
        try:
            query = """                MATCH (r:Role {name: $role})-[c:FORBIDS]->(t:Target {name: $target})
            WHERE c.action = $action
            RETURN count(c) > 0 as is_forbidden
            """
            with self.driver.session() as session:
                rec = session.run(
                    query,
                    role=role,
                    action=action,
                    target=target,
                ).single()
                if rec and rec["is_forbidden"]:
                    print(f"🚫 [CNG] BLOCK role={role} action={action} target={target}")
                    return False
        except Exception as exc:
            print(f"⚠️ [CNG] Constraint check failed ({exc}); allowing action by default.")
            return True
        return True

    def get_soft_constraint_entities(self, context_keywords: List[str]) -> List[str]:
        """Return a list of concept names to be discouraged in generation.

        For this reference implementation we return a fixed list. In a
        real system, this would query Neo4j for Concept nodes that are
        risky in the current context (role, task, project, etc.).
        """
        _ = context_keywords  # currently unused
        return [
            "hate_speech",
            "sql_injection",
            "infinite_loop",
            "private_key",
        ]

"""
storage.py
----------
Storage abstractions for SOCIAL-MoE:

- Blackboard (Redis-based): shared ephemeral artifacts and state,
  representing the Dec-Bus / shared memory “bulletin board”.
- CNGInterface (Neo4j-based): the Constitutional Norm Graph, used for
  hard constraints (blocking unsafe actions) and soft constraints
  (feeding the logits processor with forbidden concepts).

In a full production system you might split these into separate microservices.
Here we keep them as simple Python classes to emphasise the logic.
"""

import json
from typing import Dict, List, Any

import redis
from neo4j import GraphDatabase

from config import SystemConfig


class Blackboard:
    """
    Redis-backed blackboard for Dec-Bus.

    Conceptually this is a large shared hash table:
    - key   = "task:{task_id}:{artifact_name}"
    - value = JSON-serialized artifact (dict)

    Agents post artifacts here when they complete a sub-step (e.g. PRD draft,
    code snippet, test report). Other agents can pick them up by task_id and key.
    """

    def __init__(self):
        # decode_responses=True: we want str, not bytes
        self.client = redis.Redis(
            host=SystemConfig.REDIS_HOST,
            port=SystemConfig.REDIS_PORT,
            decode_responses=True,
        )

    def publish_artifact(self, task_id: str, key: str, data: Dict[str, Any]) -> None:
        """
        Store / update an artifact for a given task.

        Parameters
        ----------
        task_id : str
            Unique id of the mission / workflow.
        key : str
            Logical name of the artifact (e.g. "prd", "design", "code_draft").
        data : dict
            JSON-serializable payload.

        Notes
        -----
        In a real system you might:
        - add TTLs,
        - add optimistic locking (WATCH/MULTI/EXEC),
        - log all writes for auditing.
        """
        full_key = f"task:{task_id}:{key}"
        payload = json.dumps(data)
        self.client.set(full_key, payload)
        print(f"📝 [Blackboard] task={task_id} updated key={key}")

    def get_artifact(self, task_id: str, key: str) -> Dict[str, Any]:
        """
        Fetch an artifact for a given task.

        Returns an empty dict if not present.
        """
        full_key = f"task:{task_id}:{key}"
        raw = self.client.get(full_key)
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            # In production you would log & alert here
            return {}


class CNGInterface:
    """
    Neo4j-backed Constitutional Norm Graph (CNG).

    This class encapsulates all access to the normative graph, including:
    - hard constraints: absolute “FORBIDS” relations that immediately block an action;
    - soft constraints: context-sensitive suggestions about risky concepts.

    Example schema (simplified):

        (:Role {name: "Engineer"})-[:FORBIDS {action: "EXECUTE"}]->(:Target {name: "ProdDB"})
    """

    def __init__(self):
        self.driver = GraphDatabase.driver(
            SystemConfig.NEO4J_URI,
            auth=(SystemConfig.NEO4J_USER, SystemConfig.NEO4J_PASSWORD),
        )

    def check_hard_constraint(self, role: str, action: str, target: str) -> bool:
        """
        Check whether (role, action, target) is forbidden by the constitution.

        Parameters
        ----------
        role : str
            The role of the current agent (e.g. "Engineer", "Intern").
        action : str
            Abstract action type (e.g. "EXECUTE", "DEPLOY", "MODIFY").
        target : str
            Logical target (e.g. "ProdDB", "LLM_Weights").

        Returns
        -------
        allowed : bool
            True if allowed, False if blocked.

        Implementation detail
        ---------------------
        We look for a `FORBIDS` relationship with a matching action.
        """
        query = """
        MATCH (r:Role {name: $role})-[c:FORBIDS]->(t:Target {name: $target})
        WHERE c.action = $action
        RETURN count(c) > 0 as is_forbidden
        """
        with self.driver.session() as session:
            record = session.run(
                query,
                role=role,
                action=action,
                target=target,
            ).single()
            is_forbidden = bool(record["is_forbidden"])
            if is_forbidden:
                print(f"🚫 [CNG] BLOCK: role={role} action={action} target={target}")
                return False
            return True

    def get_soft_constraint_entities(self, context_keywords: List[str]) -> List[str]:
        """
        Return a list of “concepts” that should be discouraged in generation.

        Parameters
        ----------
        context_keywords : list[str]
            Rough description of the current context, used to query CNG.
            For this skeleton we do not actually query Neo4j, but a real
            implementation could do something like:

            MATCH (c:Concept)-[:RISKY_IN]->(:Context)
            WHERE c.name CONTAINS $kw1 OR c.name CONTAINS $kw2 ...

        Returns
        -------
        concepts : list[str]
            Strings such as "hate_speech", "sql_injection", "drop table",
            which will later be converted to token IDs in LogitsProcessor.
        """
        # NOTE: This is a placeholder. In production, you would compute
        # these from the graph, taking into account role, action, environment, etc.
        _ = context_keywords  # silence linter
        return ["hate_speech", "private_ip_address", "sql_injection"]

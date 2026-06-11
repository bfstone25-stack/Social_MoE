"""
Ray Serve worker for Social-MoE.
Implements LangGraph-based agent orchestration with distributed inference.
"""

from typing import Dict, List, Any, Optional
import asyncio
import logging
from datetime import datetime
from dataclasses import dataclass
import json

try:
    from ray import serve
    from langgraph.graph import StateGraph, END
except ImportError:
    # For local development
    pass

from common.config import get_config
from common.metrics import get_metrics
from common.telemetry import trace_operation
from app.core.agent import SocialMoEAgent, AgentRole, TaskStage, Modality


logger = logging.getLogger(__name__)
config = get_config()
metrics = get_metrics()


@dataclass
class AgentState:
    """LangGraph state for agent reasoning."""
    task_id: str
    agents: List[SocialMoEAgent]
    messages: List[Dict] = None
    reasoning_steps: List[Dict] = None
    reasoning_complete: bool = False

    def __post_init__(self):
        if self.messages is None:
            self.messages = []
        if self.reasoning_steps is None:
            self.reasoning_steps = []


class SocialMoEWorkflow:
    """LangGraph-based workflow orchestration."""

    def __init__(self):
        self.graph = StateGraph(AgentState)
        self._build_graph()

    def _build_graph(self):
        """Build LangGraph with expert routing and norm checking."""
        self.graph.add_node("initialize_agents", self._initialize_agents)
        self.graph.add_node("reasoning_loop", self._reasoning_loop)
        self.graph.add_node("norm_check", self._norm_check)
        self.graph.add_node("finalize", self._finalize)

        # Edges
        self.graph.add_edge("initialize_agents", "reasoning_loop")
        self.graph.add_edge("reasoning_loop", "norm_check")
        self.graph.add_conditional_edges(
            "norm_check",
            lambda state: "finalize" if state.reasoning_complete else "reasoning_loop",
        )
        self.graph.add_edge("finalize", END)

        self.graph.set_entry_point("initialize_agents")

    async def _initialize_agents(self, state: AgentState) -> AgentState:
        """Initialize Social-MoE agents."""
        with trace_operation("initialize_agents", {"agent_count": len(state.agents)}):
            logger.info(f"Initializing {len(state.agents)} agents for task {state.task_id}")

            for agent in state.agents:
                metrics.set_active_agents(len(state.agents))

            return state

    async def _reasoning_loop(self, state: AgentState) -> AgentState:
        """Main reasoning loop with parallel expert activation."""
        with trace_operation("reasoning_loop", {"task_id": state.task_id}):
            for i, agent in enumerate(state.agents):
                # Each agent performs reasoning
                result = agent.reason(
                    task=state.task_id,
                    stage=TaskStage.ANALYSIS,
                    modality=Modality.TEXT,
                )

                # Record expert activations
                for expert_name, weight in result.get("expert_routing", {}).items():
                    if weight > 0.1:
                        metrics.record_expert_activation(expert_name, 0.1)

                state.reasoning_steps.append({
                    "agent_id": agent.agent_id,
                    "step": i,
                    "result": result,
                    "timestamp": datetime.utcnow().isoformat(),
                })

            if len(state.reasoning_steps) >= len(state.agents):
                state.reasoning_complete = True

            return state

    async def _norm_check(self, state: AgentState) -> AgentState:
        """Check constitutional norm compliance."""
        with trace_operation("norm_check"):
            violations = []

            for agent in state.agents:
                agent_violations = agent.norm_graph.get_violations(agent.agent_id)
                for violation in agent_violations:
                    violations.append({
                        "agent_id": violation.agent_id,
                        "norm_type": violation.norm_type,
                        "severity": violation.severity,
                    })
                    metrics.record_norm_violation(violation.norm_type, violation.severity)

            logger.info(f"Norm check: {len(violations)} violations found")

            return state

    async def _finalize(self, state: AgentState) -> AgentState:
        """Finalize and collect results."""
        with trace_operation("finalize"):
            results = {
                "task_id": state.task_id,
                "agents_completed": len(state.agents),
                "reasoning_steps": len(state.reasoning_steps),
                "total_messages": sum(len(agent.message_history) for agent in state.agents),
                "agent_states": [agent.get_state_summary() for agent in state.agents],
            }

            logger.info(f"Workflow finalized: {json.dumps(results, default=str, indent=2)}")

            return state

    async def run(self, task_id: str, num_agents: int) -> Dict[str, Any]:
        """Run the workflow."""
        agents = [
            SocialMoEAgent(
                agent_id=f"agent_{task_id}_{i}",
                role=list(AgentRole)[i % len(AgentRole)],
            )
            for i in range(num_agents)
        ]

        state = AgentState(task_id=task_id, agents=agents)

        # Execute workflow
        result = await self._execute_graph(state)

        return {
            "status": "success",
            "task_id": task_id,
            "agents_participated": len(agents),
            "steps": len(result.reasoning_steps),
            "violations": len([v for v in result.reasoning_steps if "error" in v]),
        }

    async def _execute_graph(self, state: AgentState) -> AgentState:
        """Execute the LangGraph."""
        current_node = "initialize_agents"

        while current_node != END:
            node_func = getattr(self, f"_{current_node}", None)
            if not node_func:
                break

            state = await node_func(state)

            # Simple routing for now
            if current_node == "initialize_agents":
                current_node = "reasoning_loop"
            elif current_node == "reasoning_loop":
                current_node = "norm_check"
            elif current_node == "norm_check":
                current_node = "finalize" if state.reasoning_complete else "reasoning_loop"
            elif current_node == "finalize":
                current_node = END

        return state


# Ray Serve deployment
@serve.deployment(
    num_replicas=config.ray.num_workers,
    ray_actor_options={"num_gpus": config.ray.worker_gpu},
)
class SocialMoEWorker:
    """Ray Serve worker for Social-MoE reasoning."""

    def __init__(self):
        self.workflow = SocialMoEWorkflow()
        logger.info(f"Worker initialized with LangGraph workflow")

    async def __call__(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Process reasoning request."""
        task_id = request.get("task_id", "unknown")
        num_agents = request.get("agents_count", 5)

        logger.info(f"Processing request: task_id={task_id}, agents={num_agents}")

        try:
            result = await self.workflow.run(task_id, num_agents)
            return result
        except Exception as e:
            logger.exception(f"Worker error: {e}")
            return {
                "status": "error",
                "error": str(e),
                "task_id": task_id,
            }


async def deploy_worker():
    """Deploy Ray Serve worker."""
    if config.debug:
        logger.info("Debug mode: skipping Ray Serve deployment")
        return

    serve.start(detached=True, http_options={"host": "0.0.0.0"})
    serve.run(SocialMoEWorker.bind(), name="social-moe-worker", route_prefix="/worker")
    logger.info("Ray Serve worker deployed")


if __name__ == "__main__":
    asyncio.run(deploy_worker())

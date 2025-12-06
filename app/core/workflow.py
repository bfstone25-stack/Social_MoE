"""app/core/workflow.py
-------------------------
Workflow definitions for Social MoE using Ray Workflows.

For demonstration, we define a simple three-stage mission:
    Plan (Architect) -> Code (Engineer) -> Test (QA).
"""
import ray
from ray import workflow

from app.core.agent import SocialAgent


@ray.remote
def plan_phase(task_id: str, goal: str) -> str:
    """Stage 1: planning / PRD drafting by an Architect agent."""
    agent = SocialAgent.remote(agent_id="planner_01", role="Architect")
    instruction = f"Draft PRD for: {goal}"
    result = ray.get(agent.run_step.remote(task_id, instruction))
    return result.get("output", "Planning failed")


@ray.remote
def code_phase(task_id: str, prd: str) -> str:
    """Stage 2: implementation by an Engineer agent."""
    agent = SocialAgent.remote(agent_id="coder_01", role="Engineer")
    instruction = f"Implement based on PRD: {prd}"
    result = ray.get(agent.run_step.remote(task_id, instruction))
    return result.get("output", "Coding failed")


@ray.remote
def test_phase(task_id: str, code: str) -> str:
    """Stage 3: testing / QA."""
    agent = SocialAgent.remote(agent_id="qa_01", role="QA")
    instruction = f"Test the following code:\n{code}"
    result = ray.get(agent.run_step.remote(task_id, instruction))
    # For the reference implementation we return a simple marker.
    _ = result
    return "Tests Passed (Mock)"


def build_mission_workflow(mission_id: str, goal: str):
    """Build a simple DAG: plan -> code -> test.

    The returned object is a Ray Workflow that can be run with:
        workflow.run_async(dag, workflow_id=mission_id)
    """
    step1 = plan_phase.bind(mission_id, goal)
    step2 = code_phase.bind(mission_id, step1)
    step3 = test_phase.bind(mission_id, step2)
    return step3

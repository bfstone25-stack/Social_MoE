"""app/core/workflow.py
-------------------------
Workflow definitions for Social MoE using Ray Workflows.

For demonstration, we define a simple three-stage mission:
    Plan (Architect) -> Code (Engineer) -> Test (QA).
"""
import ray


@ray.remote
def plan_phase(task_id: str, goal: str) -> str:
    """Stage 1: planning / PRD drafting."""
    return f"[Architect] PRD for task {task_id}: {goal[:80]}"


@ray.remote
def code_phase(task_id: str, prd: str) -> str:
    """Stage 2: implementation."""
    return f"[Engineer] Implementation based on: {prd[:80]}"


@ray.remote
def test_phase(task_id: str, code: str) -> str:
    """Stage 3: testing / QA."""
    return "Tests Passed"


def build_mission_workflow(mission_id: str, goal: str):
    """Build a DAG: plan -> code -> test. Returns a Ray ObjectRef."""
    step1 = plan_phase.remote(mission_id, goal)
    prd = ray.get(step1)
    step2 = code_phase.remote(mission_id, prd)
    code = ray.get(step2)
    step3 = test_phase.remote(mission_id, code)
    return step3  # ObjectRef; caller does ray.get(step3)

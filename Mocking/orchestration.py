"""
orchestration.py
----------------
High-level orchestration for SOCIAL-MoE.

This module defines:
- A simple 3-stage workflow (plan -> code -> test) implemented with Ray tasks;
- A FastAPI gateway that:
  * accepts a mission goal,
  * triggers the workflow asynchronously via Ray Workflows,
  * exposes endpoints to query mission status.

In a full system:
- there would be more stages (review, deploy, post-mortems...);
- agents might be long-lived and reused across missions;
- workflows could include conditional branches and retries.
"""

from typing import Dict

import ray
from ray import workflow
from fastapi import FastAPI, BackgroundTasks
import uvicorn

from agent_core import SocialAgent
from config import SystemConfig
from observability import tracer


app = FastAPI(title="SOCIAL-MoE Gateway")


# --- Workflow stages -------------------------------------------------------


@ray.remote
def plan_phase(task_id: str, task_input: str) -> str:
    """
    Stage 1: Planning / PRD drafting.

    This simulates an Architect agent producing a product requirement document
    based on a high-level user goal.
    """
    agent = SocialAgent.remote(agent_id="planner_01", role="Architect")
    instruction = f"Draft a PRD for: {task_input}"
    result = ray.get(agent.run_step.remote(task_id, instruction))
    return result.get("output", "")


@ray.remote
def code_phase(task_id: str, prd_content: str) -> str:
    """
    Stage 2: Implementation.

    An Engineer agent receives the PRD content and produces code.
    """
    agent = SocialAgent.remote(agent_id="coder_01", role="Engineer")
    instruction = f"Implement the following PRD:\n{prd_content}"
    result = ray.get(agent.run_step.remote(task_id, instruction))
    return result.get("output", "")


@ray.remote
def test_phase(task_id: str, code_content: str) -> str:
    """
    Stage 3: Testing.

    A QA agent verifies the generated code; in this skeleton we just return
    a dummy result to illustrate the flow.
    """
    agent = SocialAgent.remote(agent_id="tester_01", role="QA")
    instruction = f"Review and test the following code:\n{code_content}"
    result = ray.get(agent.run_step.remote(task_id, instruction))
    # For the skeleton we ignore the detailed output.
    _ = result
    return "All tests passed (mock result)."


def build_workflow(mission_id: str, user_request: str):
    """
    Assemble a simple DAG: plan -> code -> test.

    Each stage passes its result as input to the next one.
    """
    step1 = plan_phase.bind(mission_id, user_request)
    step2 = code_phase.bind(mission_id, step1)
    step3 = test_phase.bind(mission_id, step2)
    return step3


# --- FastAPI Gateway -------------------------------------------------------


@app.post("/start_mission")
async def start_mission(request: Dict[str, str], background_tasks: BackgroundTasks):
    """
    External entrypoint for starting a mission.

    Request JSON:
    {
        "goal": "Build a shopping website"
    }

    Response JSON:
    {
        "mission_id": "...",
        "status": "STARTED",
        "tracking_url": "http://..."
    }
    """
    user_goal = request.get("goal", "Build a demo website")
    mission_id = f"mission_{int(ray.time.time())}"

    with tracer.start_as_current_span("Gateway.start_mission") as span:
        span.set_attribute("mission.id", mission_id)
        span.set_attribute("mission.goal", user_goal)

    print(f"🚀 New mission: {mission_id}, goal={user_goal}")

    # Build DAG and run asynchronously via Ray Workflows.
    flow = build_workflow(mission_id, user_goal)
    workflow.run_async(flow, workflow_id=mission_id)

    return {
        "mission_id": mission_id,
        "status": "STARTED",
        "tracking_url": f"http://localhost:3000/trace/{mission_id}",  # hypothetical Grafana UI
    }


@app.get("/status/{mission_id}")
def get_status(mission_id: str):
    """
    Query mission status from Ray Workflows.

    Possible statuses: RUNNING, SUCCESSFUL, FAILED, etc.
    """
    status = workflow.get_status(mission_id)
    return {
        "mission_id": mission_id,
        "status": str(status),
    }


if __name__ == "__main__":
    # In development you can start everything from here.
    # In production you would run this behind a process manager (systemd, supervisord, k8s).
    ray.init(address=SystemConfig.RAY_ADDRESS, ignore_reinit_error=True)

    print("🏛️ SOCIAL-MoE Gateway listening on 0.0.0.0:8000 ...")
    uvicorn.run(app, host="0.0.0.0", port=8000)

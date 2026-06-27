"""main.py
-----------
Enterprise entrypoint for the Social MoE system.

Responsibilities:
- Initialize / connect to Ray.
- Start Ray Serve and deploy expert services.
- Expose a FastAPI gateway for mission submission and status queries.
"""
from typing import Dict
import time

import ray
from ray import serve, workflow
from fastapi import FastAPI
import uvicorn

from app.infrastructure import init_ray_cluster, tracer
from app.services.experts import CodeExpertService
from app.core.workflow import build_mission_workflow


app = FastAPI(title="Social MoE Enterprise Gateway")


@app.on_event("startup")
async def on_startup() -> None:
    """FastAPI startup hook: initialize Ray and deploy expert services."""
    print("🚀 Initializing Social MoE system ...")
    # 1. Connect to Ray
    init_ray_cluster()

    # 2. Start Ray Serve and deploy the R-MoE expert layer
    print("🧠 Deploying expert model services (R-MoE layer) ...")
    try:
        serve.start(detached=True)
    except RuntimeError:
        # Serve may already be running; that is fine.
        pass

    try:
        CodeExpertService.deploy()
        print("✅ CodeExpert service is ready.")
    except Exception as exc:
        print(f"⚠️ Expert deployment warning: {exc}")


@app.post("/mission/start")
async def start_mission(payload: Dict[str, str]):
    """Receive an external mission request and start the Ray Workflow."""
    goal = payload.get("goal", "Build a hello world app")
    mission_id = f"mission_{int(time.time())}"

    with tracer.start_as_current_span("Gateway.start_mission") as span:
        span.set_attribute("mission.id", mission_id)
        span.set_attribute("mission.goal", goal)

    print(f"📨 Received mission: {mission_id} | goal: {goal}")

    dag = build_mission_workflow(mission_id, goal)
    workflow.run_async(dag, workflow_id=mission_id)

    return {
        "mission_id": mission_id,
        "status": "STARTED",
        "trace_url": f"http://localhost:16686/trace/{mission_id}",  # Jaeger UI
        "dashboard_url": "http://localhost:8265",  # Ray Dashboard
    }


@app.get("/mission/{mission_id}")
def get_mission_status(mission_id: str):
    """Return status of a mission based on Ray Workflow metadata."""
    try:
        status = workflow.get_status(mission_id)
        return {"mission_id": mission_id, "status": str(status)}
    except Exception:
        return {"mission_id": mission_id, "status": "UNKNOWN"}


if __name__ == "__main__":
    # Local development entrypoint
    uvicorn.run(app, host="0.0.0.0", port=8000)

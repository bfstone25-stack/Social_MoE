"""main.py
-----------
Enterprise entrypoint for the Social MoE system.

Responsibilities:
- Initialize / connect to Ray.
- Start Ray Serve and deploy expert services.
- Expose a FastAPI gateway for mission submission and status queries.
"""
from typing import Dict
import asyncio
import time

import ray
from ray import serve
from fastapi import FastAPI
import uvicorn

from app.infrastructure import init_ray_cluster, tracer
from app.services.experts import CodeExpertService
from app.core.workflow import build_mission_workflow

app = FastAPI(title="Social MoE Enterprise Gateway")

# In-memory mission status store (replaces ray.workflow state tracking)
_mission_status: Dict[str, str] = {}


@app.on_event("startup")
async def on_startup() -> None:
    """FastAPI startup hook: initialize Ray and deploy expert services."""
    print("🚀 Initializing Social MoE system ...")
    # 1. Connect to Ray
    init_ray_cluster()

    # 2. Start Ray Serve and deploy the R-MoE expert layer
    print("🧠 Deploying expert model services (R-MoE layer) ...")
    try:
        # Port 8021: avoid conflict with HSM-LCR on 8000
        serve.start(detached=True, http_options={"host": "127.0.0.1", "port": 8021})
    except RuntimeError:
        # Serve may already be running; that is fine.
        pass

    try:
        CodeExpertService.deploy()
        print("✅ CodeExpert service is ready.")
    except Exception as exc:
        print(f"⚠️ Expert deployment warning: {exc}")


async def _run_mission_bg(mission_id: str, dag) -> None:
    """Run the mission workflow as an asyncio background task."""
    _mission_status[mission_id] = "RUNNING"
    try:
        # build_mission_workflow returns a Ray remote DAG; execute it
        if asyncio.iscoroutine(dag):
            await dag
        else:
            await asyncio.get_event_loop().run_in_executor(None, ray.get, dag.remote() if hasattr(dag, "remote") else dag)
        _mission_status[mission_id] = "COMPLETED"
    except Exception as exc:
        print(f"Mission {mission_id} failed: {exc}")
        _mission_status[mission_id] = "FAILED"


@app.post("/mission/start")
async def start_mission(payload: Dict[str, str]):
    """Receive an external mission request and start the workflow."""
    goal = payload.get("goal", "Build a hello world app")
    mission_id = f"mission_{int(time.time())}"

    with tracer.start_as_current_span("Gateway.start_mission") as span:
        span.set_attribute("mission.id", mission_id)
        span.set_attribute("mission.goal", goal)

    print(f"📨 Received mission: {mission_id} | goal: {goal}")

    dag = build_mission_workflow(mission_id, goal)
    asyncio.create_task(_run_mission_bg(mission_id, dag))

    return {
        "mission_id": mission_id,
        "status": "STARTED",
        "trace_url": f"http://localhost:16686/trace/{mission_id}",
        "dashboard_url": "http://localhost:8265",
    }


@app.get("/mission/{mission_id}")
def get_mission_status(mission_id: str):
    """Return status of a mission."""
    status = _mission_status.get(mission_id, "UNKNOWN")
    return {"mission_id": mission_id, "status": status}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)

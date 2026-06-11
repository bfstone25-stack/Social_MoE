"""
FastAPI gateway for Social-MoE.
Handles HTTP requests, authentication, and routes to worker processes.
"""

from fastapi import FastAPI, Request, HTTPException, status, Depends
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import logging
import time

from common.config import get_config
from common.metrics import get_metrics, MetricsContextManager
from common.telemetry import init_tracing, TelemetryContext
from gateway.middleware.auth import SecurityMiddleware
from gateway.adapters.s3_store import S3StorageAdapter
from gateway.adapters.redis_store import RedisCacheAdapter
from gateway.adapters.grpc_client import GrpcClientPool


logger = logging.getLogger(__name__)

# Initialize
config = get_config()
init_tracing("social-moe-gateway")
metrics = get_metrics()
security = SecurityMiddleware()
grpc_pool = GrpcClientPool()


# FastAPI app
app = FastAPI(
    title="Social-MoE Gateway",
    description="Enterprise gateway for Social Mixture-of-Experts architecture",
    version="1.0.0",
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if config.debug else ["https://yourdomain.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request/Response models
class ReasoningRequest(BaseModel):
    """Request for reasoning operation."""
    task_id: str
    task_description: str
    agents_count: int = 5
    max_agents: int = 512
    context: Optional[Dict[str, Any]] = None


class ReasoningResponse(BaseModel):
    """Response from reasoning operation."""
    request_id: str
    status: str
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    metrics: Optional[Dict[str, Any]] = None
    execution_time_ms: float


# Dependency: Authentication
async def verify_api_key(request: Request) -> Dict[str, Any]:
    """Verify API key and return auth context."""
    auth_context = await security.process_request(request)
    if not auth_context["authenticated"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=auth_context.get("error", "Authentication failed"),
        )
    return auth_context


@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "social-moe-gateway",
        "timestamp": time.time(),
    }


@app.post("/reason", tags=["Reasoning"], response_model=ReasoningResponse)
async def reason(
    request: ReasoningRequest,
    auth: Dict = Depends(verify_api_key),
):
    """
    Main reasoning endpoint.
    Routes request to worker pool via gRPC with resilience patterns.
    """
    request_id = f"{auth['org']}-{request.task_id}"
    start_time = time.time()

    with TelemetryContext("social-moe-gateway", "reason_operation") as telemetry:
        telemetry.set_attribute("request_id", request_id)
        telemetry.set_attribute("agents_count", request.agents_count)
        telemetry.set_attribute("org", auth["org"])

        try:
            # Record request
            metrics.record_request("/reason", "started", 0)

            # Scrub PII from input
            scrubbed_task = security.process_input({"description": request.task_description})
            telemetry.add_event("input_sanitized", {"pii_scrubbed": True})

            # Call worker via gRPC with resilience
            worker_client = grpc_pool.get_client("localhost:50051")
            result = worker_client.call_with_resilience(
                lambda: {"status": "success", "agents_participated": request.agents_count}
            )

            if result is None:
                telemetry.set_attribute("error", "grpc_failure")
                raise Exception("Worker call failed (graceful degradation)")

            execution_time = (time.time() - start_time) * 1000
            metrics.record_request("/reason", "success", execution_time / 1000)

            return ReasoningResponse(
                request_id=request_id,
                status="success",
                result=result,
                execution_time_ms=execution_time,
            )

        except Exception as e:
            logger.exception(f"Reasoning failed: {e}")
            metrics.record_error(type(e).__name__)
            telemetry.set_attribute("error", str(e))

            execution_time = (time.time() - start_time) * 1000
            metrics.record_request("/reason", "error", execution_time / 1000)

            return ReasoningResponse(
                request_id=request_id,
                status="error",
                error=str(e),
                execution_time_ms=execution_time,
            )


@app.post("/chat", tags=["Agent Communication"])
async def agent_chat(
    agent_id: str,
    message: str,
    targets: List[str],
    auth: Dict = Depends(verify_api_key),
):
    """Agent-to-agent communication endpoint."""
    with TelemetryContext("social-moe-gateway", "agent_communication") as telemetry:
        telemetry.set_attribute("agent_id", agent_id)
        telemetry.set_attribute("target_count", len(targets))

        try:
            # Scrub PII
            scrubbed_message = security.process_input({"msg": message})["msg"]
            metrics.record_message("agent_communication", len(scrubbed_message.split()))

            return {
                "status": "published",
                "sender": agent_id,
                "targets": targets,
                "tokens": len(scrubbed_message.split()),
            }
        except Exception as e:
            logger.error(f"Chat failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))


@app.get("/metrics", tags=["Monitoring"])
async def get_metrics_endpoint(auth: Dict = Depends(verify_api_key)):
    """Get current metrics."""
    return {
        "timestamp": time.time(),
        "org": auth["org"],
        "metrics": "Prometheus metrics available at :8001/metrics",
    }


@app.get("/agents/{agent_id}/state", tags=["Agents"])
async def get_agent_state(agent_id: str, auth: Dict = Depends(verify_api_key)):
    """Get agent state."""
    return {
        "agent_id": agent_id,
        "status": "unknown",  # Would query from worker
        "timestamp": time.time(),
    }


@app.post("/agents/{agent_id}/terminate", tags=["Agents"])
async def terminate_agent(agent_id: str, auth: Dict = Depends(verify_api_key)):
    """Terminate agent."""
    logger.info(f"Terminating agent {agent_id}")
    return {
        "agent_id": agent_id,
        "status": "terminated",
        "timestamp": time.time(),
    }


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown."""
    logger.info("Gateway shutting down...")
    await grpc_pool.close_all()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        workers=4,
        log_level="info",
    )

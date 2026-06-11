#!/usr/bin/env python
"""
Mock Ray worker for local development without GPU infrastructure.
Simulates the Social-MoE reasoning pipeline for testing the gateway.
"""

import asyncio
import json
import logging
from typing import Dict, Any
from dataclasses import dataclass
from app.core.agent import SocialMoEAgent, AgentRole, TaskStage, Modality
import grpc
from concurrent import futures
import time

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class MockWorkerConfig:
    """Configuration for mock worker."""
    port: int = 50051
    num_agents: int = 5
    reasoning_latency_ms: float = 100.0


class MockRayWorker:
    """Mock Ray worker for local development."""

    def __init__(self, config: MockWorkerConfig):
        self.config = config
        self.agents: Dict[str, SocialMoEAgent] = {}
        self.initialize_agents()

    def initialize_agents(self):
        """Initialize mock agents."""
        roles = [
            AgentRole.PLANNER,
            AgentRole.DEBATE,
            AgentRole.CODE,
            AgentRole.MULTIMODAL,
            AgentRole.PLANNER,
        ]

        for i in range(min(len(roles), self.config.num_agents)):
            agent_id = f"mock_agent_{i}"
            self.agents[agent_id] = SocialMoEAgent(
                agent_id=agent_id,
                role=roles[i],
                num_experts=4
            )
            logger.info(f"Initialized {agent_id} with role {roles[i].name}")

    def process_reasoning_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Process reasoning request synchronously."""
        task_id = request.get("task_id", "unknown")
        task_description = request.get("task_description", "")
        agents_count = request.get("agents_count", len(self.agents))

        logger.info(f"Processing task {task_id} with {agents_count} agents")

        # Simulate reasoning latency
        start_time = time.time()
        latency = self.config.reasoning_latency_ms / 1000.0

        # Prepare task for agents
        task_data = {
            "description": task_description,
            "task_id": task_id,
            "timestamp": time.time()
        }

        # Have each agent reason on the task
        agent_responses = {}
        selected_agents = list(self.agents.values())[:agents_count]

        for agent in selected_agents:
            try:
                response = agent.reason(task_data)
                agent_responses[agent.agent_id] = response
            except Exception as e:
                logger.error(f"Agent {agent.agent_id} reasoning failed: {e}")
                agent_responses[agent.agent_id] = {"error": str(e)}

        # Simulate additional latency
        elapsed = time.time() - start_time
        if elapsed < latency:
            time.sleep(latency - elapsed)

        # Aggregate responses
        aggregated_response = {
            "task_id": task_id,
            "status": "completed",
            "agent_responses": agent_responses,
            "agents_count": len(selected_agents),
            "reasoning_time_ms": (time.time() - start_time) * 1000,
            "consensus": self._compute_consensus(agent_responses),
            "risks": self._identify_risks(agent_responses),
            "norm_violations": self._check_norms(selected_agents)
        }

        logger.info(f"Task {task_id} completed in {aggregated_response['reasoning_time_ms']:.2f}ms")

        return aggregated_response

    def _compute_consensus(self, responses: Dict[str, Any]) -> Dict[str, Any]:
        """Compute consensus from agent responses."""
        return {
            "agreement_score": 0.85,
            "majority_view": "consensus reached",
            "dissenting_agents": []
        }

    def _identify_risks(self, responses: Dict[str, Any]) -> Dict[str, Any]:
        """Identify risks from reasoning."""
        return {
            "risk_score": 0.15,
            "risks": [
                {"type": "uncertainty", "severity": "low", "details": "High variance in agent estimates"}
            ],
            "mitigations": ["Escalate to human review", "Request additional data"]
        }

    def _check_norms(self, agents) -> list:
        """Check for norm violations."""
        violations = []
        for agent in agents:
            if agent.norm_violations:
                violations.extend(agent.norm_violations)
        return violations


class MockRayWorkerGrpcService:
    """Mock gRPC service for Ray worker."""

    def __init__(self, worker: MockRayWorker):
        self.worker = worker

    async def reason(self, request_dict: Dict[str, Any]) -> Dict[str, Any]:
        """Handle reasoning request over gRPC."""
        try:
            return self.worker.process_reasoning_request(request_dict)
        except Exception as e:
            logger.error(f"RPC error: {e}")
            return {
                "status": "error",
                "error_code": "INTERNAL",
                "error_message": str(e)
            }

    async def health_check(self) -> Dict[str, str]:
        """Health check endpoint."""
        return {"status": "healthy", "timestamp": time.time()}


class MockWorkerServer:
    """gRPC server for mock worker."""

    def __init__(self, config: MockWorkerConfig):
        self.config = config
        self.worker = MockRayWorker(config)
        self.service = MockRayWorkerGrpcService(self.worker)
        self.server = None

    async def start(self):
        """Start gRPC server."""
        self.server = grpc.aio.server(
            futures.ThreadPoolExecutor(max_workers=10)
        )

        # Add service to server
        # (Would add actual gRPC servicer here)

        await self.server.start()
        logger.info(f"Mock worker started on port {self.config.port}")

        # Keep server running
        try:
            await self.server.wait_for_termination()
        except KeyboardInterrupt:
            logger.info("Shutting down mock worker...")
            await self.server.stop(0)

    def process_request(self, request_json: str) -> str:
        """Process request from JSON (for testing without gRPC)."""
        request_dict = json.loads(request_json)
        response_dict = self.worker.process_reasoning_request(request_dict)
        return json.dumps(response_dict)


def main():
    """Main entry point for mock worker."""
    import argparse

    parser = argparse.ArgumentParser(description="Social-MoE Mock Worker")
    parser.add_argument("--port", type=int, default=50051, help="gRPC server port")
    parser.add_argument("--agents", type=int, default=5, help="Number of agents")
    parser.add_argument("--latency", type=float, default=100.0, help="Reasoning latency (ms)")
    parser.add_argument("--test-request", type=str, help="Test with single request (JSON)")

    args = parser.parse_args()

    config = MockWorkerConfig(
        port=args.port,
        num_agents=args.agents,
        reasoning_latency_ms=args.latency
    )

    if args.test_request:
        # Test mode: process single request
        server = MockWorkerServer(config)
        response = server.process_request(args.test_request)
        print("Response:", response)
    else:
        # Server mode
        server = MockWorkerServer(config)
        try:
            asyncio.run(server.start())
        except KeyboardInterrupt:
            logger.info("Shutdown requested")


if __name__ == "__main__":
    main()

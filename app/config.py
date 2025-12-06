"""app/config.py
------------------
Central configuration for the Social MoE enterprise implementation.

All configuration is read from environment variables (see .env) so that
the same code can run on:
  - a single development machine,
  - a Ray cluster in a data center,
  - or a Kubernetes deployment.

This file uses dataclasses to provide type hints and a structured layout.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class RaySettings:
    """Settings for the Ray cluster / runtime."""
    address: str = os.getenv("RAY_ADDRESS", "auto")
    namespace: str = os.getenv("RAY_NAMESPACE", "social-moe")


@dataclass(frozen=True)
class RedisSettings:
    """Settings for Redis, used as the shared blackboard / Dec-Bus."""
    host: str = os.getenv("REDIS_HOST", "localhost")
    port: int = int(os.getenv("REDIS_PORT", "6379"))
    db: int = int(os.getenv("REDIS_DB", "0"))
    password: str | None = os.getenv("REDIS_PASSWORD") or None
    # Default TTL for temporary artifacts in seconds
    default_ttl_seconds: int = int(os.getenv("REDIS_DEFAULT_TTL", "3600"))


@dataclass(frozen=True)
class Neo4jSettings:
    """Settings for Neo4j, which stores the Constitutional Norm Graph (CNG)."""
    uri: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user: str = os.getenv("NEO4J_USER", "neo4j")
    password: str = os.getenv("NEO4J_PASSWORD", "password")


@dataclass(frozen=True)
class ObservabilitySettings:
    """Settings for OpenTelemetry / Jaeger tracing."""
    otel_endpoint: str = os.getenv("OTEL_ENDPOINT", "http://localhost:4317")
    service_name_prefix: str = os.getenv("OTEL_SERVICE_PREFIX", "social-moe")


class SystemConfig:
    """Top-level configuration container.

    Access as:
        SystemConfig.ray
        SystemConfig.redis
        SystemConfig.neo4j
        SystemConfig.observability
    """
    ray: RaySettings = RaySettings()
    redis: RedisSettings = RedisSettings()
    neo4j: Neo4jSettings = Neo4jSettings()
    observability: ObservabilitySettings = ObservabilitySettings()

    # Expert model ids (can be overridden per environment)
    CODE_MODEL_ID: str = os.getenv("CODE_MODEL_ID", "codellama/CodeLlama-7b-hf")
    VISION_MODEL_ID: str = os.getenv("VISION_MODEL_ID", "llava-hf/llava-1.5-7b-hf")

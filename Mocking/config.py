
"""config.py

Centralized configuration for the SOCIAL-MoE reference implementation.

This module is intentionally simple: in a real production system you might
use something like pydantic / dynaconf / Hydra for typed configuration
management, environment-specific overrides, and secrets handling.

For the purposes of the paper and an open-source reference repo, this file
provides a clear, explicit place to see all external dependencies
(Redis, Neo4j, Ray, observability backends, etc.).
"""

from __future__ import annotations

import os
from dataclasses import dataclass


# -----------------------------------------------------------------------------
# Core configuration dataclasses
# -----------------------------------------------------------------------------


@dataclass(frozen=True)
class RaySettings:
    """Settings for the Ray cluster.

    Attributes
    ----------
    address:
        Ray cluster address. In production this will usually be something like
        "ray://head-node:10001". For local development, "auto" lets Ray
        auto-detect the cluster or start a local one.
    namespace:
        Optional logical namespace for isolating applications on a shared
        cluster.
    """

    address: str = os.getenv("RAY_ADDRESS", "auto")
    namespace: str = os.getenv("RAY_NAMESPACE", "social-moe")


@dataclass(frozen=True)
class RedisSettings:
    """Settings for the Redis-backed blackboard.

    Attributes
    ----------
    host / port / db:
        Standard Redis connection parameters.
    password:
        Optional password. In production this must NOT be hard-coded.
    default_ttl_seconds:
        Default TTL for ephemeral artifacts written by agents.
    """

    host: str = os.getenv("REDIS_HOST", "localhost")
    port: int = int(os.getenv("REDIS_PORT", "6379"))
    db: int = int(os.getenv("REDIS_DB", "0"))
    password: str | None = os.getenv("REDIS_PASSWORD") or None
    default_ttl_seconds: int = int(os.getenv("REDIS_DEFAULT_TTL", "3600"))


@dataclass(frozen=True)
class Neo4jSettings:
    """Settings for the Neo4j-based constraint graph (CNG).

    Attributes
    ----------
    uri:
        Bolt or Neo4j URI, e.g. "bolt://localhost:7687" or "neo4j://...".
    user / password:
        Basic auth credentials. In production you should inject these via
        a secrets manager rather than environment variables.
    """

    uri: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user: str = os.getenv("NEO4J_USER", "neo4j")
    password: str = os.getenv("NEO4J_PASSWORD", "password")


@dataclass(frozen=True)
class KafkaSettings:
    """Settings for the optional Kafka / NATS message bus.

    The reference implementation does not depend directly on Kafka,
    but we include it here so the codebase reflects the full
    architecture described in the paper.
    """

    bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    topic_prefix: str = os.getenv("KAFKA_TOPIC_PREFIX", "social-moe")


@dataclass(frozen=True)
class ObservabilitySettings:
    """Settings for OpenTelemetry / tracing / metrics backends."""

    otel_endpoint: str = os.getenv("OTEL_ENDPOINT", "http://localhost:4317")
    service_name_prefix: str = os.getenv("OTEL_SERVICE_PREFIX", "social-moe")


# -----------------------------------------------------------------------------
# Top-level facade used by the rest of the codebase
# -----------------------------------------------------------------------------


class SystemConfig:
    """Convenience façade that exposes all configuration sections.

    Usage
    -----
    >>> from config import SystemConfig
    >>> SystemConfig.redis.host
    'localhost'
    """

    # Load once at import time. In a real system you may want hot-reload.
    ray: RaySettings = RaySettings()
    redis: RedisSettings = RedisSettings()
    neo4j: Neo4jSettings = Neo4jSettings()
    kafka: KafkaSettings = KafkaSettings()
    observability: ObservabilitySettings = ObservabilitySettings()

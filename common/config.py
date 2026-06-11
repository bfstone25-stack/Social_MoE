"""
Configuration management for Social-MoE production system.
Handles environment-specific settings with proper secret management.
"""

import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional


@dataclass
class DatabaseConfig:
    """Database configuration with MLflow support."""
    backend_store_uri: str = os.getenv("MLFLOW_BACKEND_STORE_URI", "sqlite:///mlflow.db")
    default_artifact_root: str = os.getenv("MLFLOW_ARTIFACT_ROOT", "s3://social-moe-artifacts")
    host: str = os.getenv("DB_HOST", "localhost")
    port: int = int(os.getenv("DB_PORT", "5432"))
    database: str = os.getenv("DB_NAME", "social_moe")
    user: str = os.getenv("DB_USER", "postgres")
    password: str = os.getenv("DB_PASSWORD", "")


@dataclass
class StorageConfig:
    """S3/MinIO storage configuration."""
    endpoint_url: str = os.getenv("S3_ENDPOINT_URL", "http://localhost:9000")
    access_key: str = os.getenv("S3_ACCESS_KEY", "minioadmin")
    secret_key: str = os.getenv("S3_SECRET_KEY", "minioadmin")
    bucket_name: str = os.getenv("S3_BUCKET", "social-moe-artifacts")
    region: str = os.getenv("S3_REGION", "us-east-1")


@dataclass
class CacheConfig:
    """Redis cache configuration."""
    host: str = os.getenv("REDIS_HOST", "localhost")
    port: int = int(os.getenv("REDIS_PORT", "6379"))
    db: int = int(os.getenv("REDIS_DB", "0"))
    ttl_seconds: int = int(os.getenv("CACHE_TTL", "3600"))


@dataclass
class SecurityConfig:
    """Security and authentication settings."""
    api_keys: dict = None  # Load from env or secrets manager
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "20"))
    enable_pii_scrubbing: bool = os.getenv("ENABLE_PII_SCRUBBING", "true").lower() == "true"
    enable_https: bool = os.getenv("ENABLE_HTTPS", "true").lower() == "true"
    secret_key: str = os.getenv("SECRET_KEY", "dev-key-change-in-production")

    def __post_init__(self):
        if self.api_keys is None:
            # Load from environment or use default dev key
            self.api_keys = {
                "dev-key": {"org": "dev", "tier": "free"},
                os.getenv("API_KEY", "default-key"): {"org": "prod", "tier": "premium"}
            }


@dataclass
class RayConfig:
    """Ray cluster configuration."""
    redis_host: str = os.getenv("RAY_REDIS_HOST", "localhost")
    redis_port: int = int(os.getenv("RAY_REDIS_PORT", "6379"))
    num_workers: int = int(os.getenv("RAY_NUM_WORKERS", "2"))
    worker_gpu: float = float(os.getenv("RAY_WORKER_GPU", "0.5"))
    max_concurrent_tasks: int = int(os.getenv("RAY_MAX_TASKS", "100"))
    namespace: str = os.getenv("RAY_NAMESPACE", "social-moe")


@dataclass
class ObservabilityConfig:
    """Observability and monitoring configuration."""
    prometheus_port: int = int(os.getenv("PROMETHEUS_PORT", "8001"))
    jaeger_host: str = os.getenv("JAEGER_HOST", "localhost")
    jaeger_port: int = int(os.getenv("JAEGER_PORT", "6831"))
    enable_tracing: bool = os.getenv("ENABLE_TRACING", "true").lower() == "true"
    enable_metrics: bool = os.getenv("ENABLE_METRICS", "true").lower() == "true"
    log_level: str = os.getenv("LOG_LEVEL", "INFO")


@dataclass
class AgentConfig:
    """Social-MoE agent configuration."""
    num_experts: int = int(os.getenv("NUM_EXPERTS", "4"))
    expert_types: list = None  # ["planning", "debate", "code", "multimodal"]
    max_agents: int = int(os.getenv("MAX_AGENTS", "512"))
    communication_bus_timeout: float = float(os.getenv("BUS_TIMEOUT", "30.0"))
    norm_violation_penalty: float = float(os.getenv("NORM_PENALTY", "0.1"))
    
    def __post_init__(self):
        if self.expert_types is None:
            self.expert_types = ["planning", "debate", "code", "multimodal"]


@dataclass
class ResilienceConfig:
    """Fault tolerance configuration."""
    circuit_breaker_threshold: int = int(os.getenv("CB_THRESHOLD", "5"))
    circuit_breaker_timeout: float = float(os.getenv("CB_TIMEOUT", "30.0"))
    retry_max_attempts: int = int(os.getenv("RETRY_MAX_ATTEMPTS", "3"))
    retry_backoff_multiplier: float = float(os.getenv("RETRY_BACKOFF", "2.0"))
    graceful_shutdown_timeout: float = float(os.getenv("SHUTDOWN_TIMEOUT", "30.0"))


class ProductionConfig:
    """Main production configuration - single source of truth."""

    def __init__(self):
        self.env = os.getenv("ENV", "development")
        self.debug = self.env == "development"
        
        # Initialize all sub-configs
        self.database = DatabaseConfig()
        self.storage = StorageConfig()
        self.cache = CacheConfig()
        self.security = SecurityConfig()
        self.ray = RayConfig()
        self.observability = ObservabilityConfig()
        self.agent = AgentConfig()
        self.resilience = ResilienceConfig()

    def validate(self) -> bool:
        """Validate critical configuration values."""
        critical_checks = [
            self.storage.endpoint_url,
            self.storage.access_key,
            self.storage.secret_key,
            self.cache.host,
        ]
        return all(critical_checks)


@lru_cache(maxsize=1)
def get_config() -> ProductionConfig:
    """Singleton configuration instance."""
    config = ProductionConfig()
    if not config.validate():
        raise ValueError("Configuration validation failed. Check environment variables.")
    return config

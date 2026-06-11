"""
Prometheus metrics for Social-MoE monitoring.
Tracks request volume, latency, errors, and agent-specific metrics.
"""

from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry
import time


class MetricsRegistry:
    """Centralized metrics collection for Social-MoE."""

    def __init__(self):
        self.registry = CollectorRegistry()

        # Request-level metrics
        self.requests_total = Counter(
            "social_moe_requests_total",
            "Total reasoning requests",
            ["endpoint", "status"],
            registry=self.registry
        )

        self.request_latency = Histogram(
            "social_moe_request_latency_seconds",
            "Request latency in seconds",
            ["endpoint"],
            buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 10.0),
            registry=self.registry
        )

        self.errors_total = Counter(
            "social_moe_errors_total",
            "Total errors",
            ["error_type"],
            registry=self.registry
        )

        # Agent-level metrics
        self.agents_active = Gauge(
            "social_moe_agents_active",
            "Number of active agents",
            registry=self.registry
        )

        self.message_count = Counter(
            "social_moe_messages_total",
            "Total messages exchanged",
            ["message_type"],
            registry=self.registry
        )

        self.norm_violations = Counter(
            "social_moe_norm_violations_total",
            "Constitutional norm violations",
            ["norm_type", "severity"],
            registry=self.registry
        )

        # Expert routing metrics
        self.expert_activations = Counter(
            "social_moe_expert_activations_total",
            "Expert activations",
            ["expert_type"],
            registry=self.registry
        )

        self.expert_latency = Histogram(
            "social_moe_expert_latency_seconds",
            "Expert execution latency",
            ["expert_type"],
            buckets=(0.01, 0.05, 0.1, 0.5, 1.0),
            registry=self.registry
        )

        # Communication efficiency metrics
        self.communication_tokens = Counter(
            "social_moe_communication_tokens_total",
            "Total tokens in communication",
            ["channel"],
            registry=self.registry
        )

        self.cache_hits = Counter(
            "social_moe_cache_hits_total",
            "Cache hits",
            ["cache_type"],
            registry=self.registry
        )

        self.cache_misses = Counter(
            "social_moe_cache_misses_total",
            "Cache misses",
            ["cache_type"],
            registry=self.registry
        )

        # GPU/compute metrics
        self.gpu_utilization = Gauge(
            "social_moe_gpu_utilization_percent",
            "GPU utilization percentage",
            ["worker_id"],
            registry=self.registry
        )

        self.queue_depth = Gauge(
            "social_moe_queue_depth",
            "Inference queue depth",
            registry=self.registry
        )

    def record_request(self, endpoint: str, method: str = "GET", status_code: int = 200, latency_ms: float = 0, status: str = None, latency: float = None):
        """Record a request metric."""
        status_label = status or str(status_code)
        latency_sec = (latency_ms / 1000.0) if latency is None else latency
        self.requests_total.labels(endpoint=endpoint, status=status_label).inc()
        self.request_latency.labels(endpoint=endpoint).observe(latency_sec)

    def record_error(self, error_type: str, endpoint: str = ""):
        """Record an error."""
        self.errors_total.labels(error_type=error_type).inc()

    def record_agent_activation(self, agent_id: str, role: str):
        """Record agent activation."""
        self.agents_active.inc(1)

    def record_expert_activation(self, expert_type: str, weight: float = 0, latency: float = 0):
        """Record expert activation."""
        self.expert_activations.labels(expert_type=expert_type).inc()
        if latency > 0:
            self.expert_latency.labels(expert_type=expert_type).observe(latency)

    def record_norm_violation(self, norm_type: str, severity: str, agent_id: str = ""):
        """Record constitutional norm violation."""
        self.norm_violations.labels(norm_type=norm_type, severity=severity).inc()

    def record_communication(self, channel: str, tokens: int = 0):
        """Record communication on a channel."""
        self.message_count.labels(message_type=channel).inc()
        if tokens > 0:
            self.communication_tokens.labels(channel=channel).inc(tokens)

    def record_message(self, message_type: str, tokens: int = 0):
        """Record message exchange."""
        self.message_count.labels(message_type=message_type).inc()
        if tokens > 0:
            self.communication_tokens.labels(channel=message_type).inc(tokens)

    def record_cache_hit(self, cache_type: str):
        """Record cache hit."""
        self.cache_hits.labels(cache_type=cache_type).inc()

    def record_cache_miss(self, cache_type: str):
        """Record cache miss."""
        self.cache_misses.labels(cache_type=cache_type).inc()

    def set_active_agents(self, count: int):
        """Set current active agents."""
        self.agents_active.set(count)

    def set_gpu_utilization(self, worker_id: str, utilization: float = 0, percentage: float = None):
        """Set GPU utilization."""
        val = utilization if percentage is None else percentage
        self.gpu_utilization.labels(worker_id=worker_id).set(val)

    def set_queue_depth(self, depth: int):
        """Set inference queue depth."""
        self.queue_depth.set(depth)


# Global metrics instance
_metrics_instance = None


def get_metrics() -> MetricsRegistry:
    """Get or create global metrics instance."""
    global _metrics_instance
    if _metrics_instance is None:
        _metrics_instance = MetricsRegistry()
    return _metrics_instance


class MetricsContextManager:
    """Context manager for measuring operation latency."""

    def __init__(self, metrics: MetricsRegistry, operation: str, method: str = "GET"):
        self.metrics = metrics
        self.operation = operation
        self.method = method
        self.start_time = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        end_time = time.time()
        latency = end_time - self.start_time
        status = "error" if exc_type else "success"
        try:
            self.metrics.record_request(self.operation, self.method, 200 if not exc_type else 500, latency * 1000)
        except Exception:
            pass
        if exc_type:
            try:
                self.metrics.record_error(exc_type.__name__, self.operation)
            except Exception:
                pass

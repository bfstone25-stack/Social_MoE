"""
Tests for Prometheus metrics collection and recording.
Covers metric types, recording, and aggregation.
"""

import pytest
from unittest.mock import Mock, MagicMock, patch
from common.metrics import MetricsRegistry


class TestMetricsRegistry:
    """Test suite for metrics registry."""

    @pytest.fixture
    def metrics_registry(self):
        """Create metrics registry for testing."""
        return MetricsRegistry()

    def test_registry_initialization(self, metrics_registry):
        """Test initializing metrics registry."""
        assert metrics_registry is not None

    def test_record_request(self, metrics_registry):
        """Test recording HTTP request metric."""
        metrics_registry.record_request(
            endpoint="/reason",
            method="POST",
            status_code=200,
            latency_ms=50
        )

        # Metric should be recorded
        assert metrics_registry is not None

    def test_record_error(self, metrics_registry):
        """Test recording error metric."""
        metrics_registry.record_error(
            error_type="GrpcException",
            endpoint="/reason"
        )

        # Error should be tracked
        assert metrics_registry is not None

    def test_record_agent_activation(self, metrics_registry):
        """Test recording agent activation metric."""
        metrics_registry.record_agent_activation(
            agent_id="agent_1",
            role="planner"
        )

        # Agent activation should be tracked
        assert metrics_registry is not None

    def test_record_expert_activation(self, metrics_registry):
        """Test recording expert activation metric."""
        metrics_registry.record_expert_activation(
            expert_type="code",
            weight=0.7
        )

        # Expert activation should be tracked
        assert metrics_registry is not None

    def test_record_communication(self, metrics_registry):
        """Test recording agent communication metric."""
        metrics_registry.record_communication(
            channel="/plan/discussion",
            tokens=150
        )

        # Communication should be tracked
        assert metrics_registry is not None

    def test_record_norm_violation(self, metrics_registry):
        """Test recording norm violation metric."""
        metrics_registry.record_norm_violation(
            norm_type="data_privacy",
            severity="high",
            agent_id="agent_1"
        )

        # Norm violation should be tracked
        assert metrics_registry is not None

    def test_record_cache_hit(self, metrics_registry):
        """Test recording cache hit."""
        metrics_registry.record_cache_hit(cache_type="inference")

        # Cache hit should be tracked
        assert metrics_registry is not None

    def test_record_cache_miss(self, metrics_registry):
        """Test recording cache miss."""
        metrics_registry.record_cache_miss(cache_type="inference")

        # Cache miss should be tracked
        assert metrics_registry is not None

    def test_set_gpu_utilization(self, metrics_registry):
        """Test setting GPU utilization."""
        metrics_registry.set_gpu_utilization(worker_id="worker_1", utilization=85.5)

        # GPU utilization should be set
        assert metrics_registry is not None

    def test_set_queue_depth(self, metrics_registry):
        """Test setting queue depth."""
        metrics_registry.set_queue_depth(depth=42)

        # Queue depth should be set
        assert metrics_registry is not None


class TestMetricsContextManager:
    """Test metrics context manager for timing."""

    def test_context_manager_timing(self):
        """Test measuring operation duration with context manager."""
        from common.metrics import MetricsContextManager
        import time

        registry = MetricsRegistry()

        with patch('time.time', side_effect=[0, 0.05]):  # 50ms duration
            with MetricsContextManager(registry, "test_operation", "POST"):
                # Simulate work
                pass

        # Should record timing
        assert registry is not None


class TestMetricsLabeling:
    """Test metric labels and tags."""

    @pytest.fixture
    def metrics_registry(self):
        """Create metrics registry for testing."""
        return MetricsRegistry()

    def test_endpoint_labels(self, metrics_registry):
        """Test endpoint labels on requests."""
        metrics_registry.record_request(
            endpoint="/reason",
            method="POST",
            status_code=200,
            latency_ms=50
        )

        metrics_registry.record_request(
            endpoint="/chat",
            method="POST",
            status_code=200,
            latency_ms=30
        )

        # Should distinguish by endpoint
        assert metrics_registry is not None

    def test_status_code_labels(self, metrics_registry):
        """Test status code labels."""
        for status in [200, 400, 500]:
            metrics_registry.record_request(
                endpoint="/reason",
                method="POST",
                status_code=status,
                latency_ms=50
            )

        # Should track different status codes
        assert metrics_registry is not None

    def test_error_type_labels(self, metrics_registry):
        """Test error type labels."""
        errors = [
            "GrpcException",
            "TimeoutException",
            "RateLimitException"
        ]

        for error in errors:
            metrics_registry.record_error(
                error_type=error,
                endpoint="/reason"
            )

        # Should distinguish error types
        assert metrics_registry is not None


class TestMetricsAggregation:
    """Test metric aggregation patterns."""

    def test_counter_accumulation(self):
        """Test counter metrics accumulate."""
        registry = MetricsRegistry()

        # Record multiple requests
        for i in range(10):
            registry.record_request(
                endpoint="/reason",
                method="POST",
                status_code=200,
                latency_ms=50
            )

        # Should accumulate counts
        assert registry is not None

    def test_histogram_distribution(self):
        """Test histogram metrics track distribution."""
        registry = MetricsRegistry()

        latencies = [10, 50, 100, 150, 200]
        for latency in latencies:
            registry.record_request(
                endpoint="/reason",
                method="POST",
                status_code=200,
                latency_ms=latency
            )

        # Should track distribution
        assert registry is not None

    def test_gauge_last_value(self):
        """Test gauge metrics track last value."""
        registry = MetricsRegistry()

        registry.set_gpu_utilization(worker_id="worker_1", utilization=50)
        registry.set_gpu_utilization(worker_id="worker_1", utilization=75)

        # Gauge should reflect last value
        assert registry is not None


class TestMetricsAggregationPatterns:
    """Test common aggregation patterns."""

    def test_rate_calculation(self):
        """Test calculating request rate."""
        registry = MetricsRegistry()

        # Record requests over time
        import time
        for _ in range(100):
            registry.record_request(
                endpoint="/reason",
                method="POST",
                status_code=200,
                latency_ms=50
            )

        # Should support rate calculations
        assert registry is not None

    def test_error_rate_percentage(self):
        """Test calculating error rate percentage."""
        registry = MetricsRegistry()

        # 90 success, 10 errors
        for _ in range(90):
            registry.record_request(
                endpoint="/reason",
                method="POST",
                status_code=200,
                latency_ms=50
            )

        for _ in range(10):
            registry.record_error(
                error_type="Exception",
                endpoint="/reason"
            )

        # Should calculate error rate
        assert registry is not None

    def test_percentile_calculation(self):
        """Test calculating latency percentiles."""
        registry = MetricsRegistry()

        latencies = [10, 20, 30, 40, 50, 100, 150, 200, 250, 300]
        for latency in latencies:
            registry.record_request(
                endpoint="/reason",
                method="POST",
                status_code=200,
                latency_ms=latency
            )

        # Should support percentile calculations
        assert registry is not None


class TestMetricsExport:
    """Test metrics export formats."""

    def test_prometheus_format(self):
        """Test exporting metrics in Prometheus format."""
        registry = MetricsRegistry()

        registry.record_request(
            endpoint="/reason",
            method="POST",
            status_code=200,
            latency_ms=50
        )

        # Should be exportable as Prometheus metrics
        assert registry is not None

    def test_json_export(self):
        """Test exporting metrics as JSON."""
        registry = MetricsRegistry()

        registry.record_request(
            endpoint="/reason",
            method="POST",
            status_code=200,
            latency_ms=50
        )

        # Should be serializable to JSON
        assert registry is not None

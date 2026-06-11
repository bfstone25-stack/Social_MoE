"""
Tests for gRPC resilience patterns.
"""

import pytest
import asyncio
import grpc
from unittest.mock import Mock, patch
from gateway.adapters.grpc_client import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitState,
    ExponentialBackoffRetry,
    ResilientGrpcClient,
    GrpcClientPool,
)


class TestCircuitBreaker:
    """Test circuit breaker pattern."""

    def test_circuit_breaker_closed_state(self):
        """Test normal operation in CLOSED state."""
        cb = CircuitBreaker(CircuitBreakerConfig(failure_threshold=3))
        
        def success_func():
            return "success"
        
        result = cb.call(success_func)
        assert result == "success"
        assert cb.state == CircuitState.CLOSED

    def test_circuit_breaker_open_after_failures(self):
        """Test circuit opens after threshold failures."""
        cb = CircuitBreaker(CircuitBreakerConfig(failure_threshold=3))
        
        def fail_func():
            raise Exception("Test error")
        
        # Trigger failures
        for i in range(3):
            with pytest.raises(Exception):
                cb.call(fail_func)
        
        assert cb.state == CircuitState.OPEN
        
        # Next call should fail immediately
        with pytest.raises(Exception, match="Circuit breaker OPEN"):
            cb.call(fail_func)

    def test_circuit_breaker_half_open_recovery(self):
        """Test recovery through HALF_OPEN state."""
        cb = CircuitBreaker(CircuitBreakerConfig(
            failure_threshold=2,
            recovery_timeout=0.1,
        ))
        
        def fail_func():
            raise Exception("Test error")
        
        def success_func():
            return "recovered"
        
        # Open the circuit
        for _ in range(2):
            with pytest.raises(Exception):
                cb.call(fail_func)
        
        assert cb.state == CircuitState.OPEN
        
        # Wait for recovery timeout
        import time
        time.sleep(0.2)
        
        # Should transition to HALF_OPEN and attempt recovery
        result = cb.call(success_func)
        assert result == "recovered"
        assert cb.state == CircuitState.HALF_OPEN
        
        # After threshold successes, should close
        result = cb.call(success_func)
        assert cb.state == CircuitState.CLOSED


class TestExponentialBackoffRetry:
    """Test exponential backoff retry strategy."""

    def test_retry_success_on_first_attempt(self):
        """Test immediate success."""
        retry = ExponentialBackoffRetry(max_attempts=3)
        
        call_count = 0
        def success_func():
            nonlocal call_count
            call_count += 1
            return "success"
        
        result = retry.call(success_func)
        assert result == "success"
        assert call_count == 1

    def test_retry_eventual_success(self):
        """Test retry until success."""
        retry = ExponentialBackoffRetry(
            max_attempts=3,
            base_delay=0.01,  # Short delay for testing
        )
        
        call_count = 0
        def eventual_success():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                error = grpc.RpcError()
                error.code = lambda: grpc.StatusCode.UNAVAILABLE
                raise error
            return "success"
        
        result = retry.call(eventual_success)
        assert result == "success"
        assert call_count == 3

    def test_retry_max_attempts_exceeded(self):
        """Test failure after max attempts."""
        retry = ExponentialBackoffRetry(max_attempts=2)
        
        def always_fail():
            error = grpc.RpcError()
            error.code = lambda: grpc.StatusCode.UNAVAILABLE
            raise error
        
        with pytest.raises(grpc.RpcError):
            retry.call(always_fail)


class TestResilientGrpcClient:
    """Test resilient gRPC client."""

    @pytest.mark.asyncio
    async def test_resilient_call_success(self):
        """Test successful resilient call."""
        client = ResilientGrpcClient("localhost:50051")
        
        result = client.call_with_resilience(lambda: "success")
        assert result == "success"

    @pytest.mark.asyncio
    async def test_resilient_call_failure_degradation(self):
        """Test graceful degradation on failure."""
        client = ResilientGrpcClient("localhost:50051")
        
        def fail_func():
            raise Exception("Service unavailable")
        
        result = client.call_with_resilience(fail_func)
        # Should return None (graceful degradation)
        assert result is None


class TestGrpcClientPool:
    """Test gRPC client pool."""

    def test_pool_creates_clients(self):
        """Test pool creates and caches clients."""
        pool = GrpcClientPool()
        
        client1 = pool.get_client("localhost:50051")
        client2 = pool.get_client("localhost:50051")
        
        # Should return same cached instance
        assert client1 is client2

    def test_pool_multiple_targets(self):
        """Test pool handles multiple targets."""
        pool = GrpcClientPool()
        
        client1 = pool.get_client("localhost:50051")
        client2 = pool.get_client("localhost:50052")
        
        assert client1 is not client2
        assert pool.get_client("localhost:50051") is client1
        assert pool.get_client("localhost:50052") is client2

    @pytest.mark.asyncio
    async def test_pool_health_stats(self):
        """Test pool provides health statistics."""
        pool = GrpcClientPool()
        
        pool.get_client("localhost:50051")
        pool.get_client("localhost:50052")
        
        stats = pool.get_stats()
        assert stats["total_clients"] == 2
        assert len(stats["clients"]) == 2
        
        await pool.close_all()

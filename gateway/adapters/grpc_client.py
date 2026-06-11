"""
gRPC client adapter with resilience patterns.
Implements circuit breaker, exponential backoff, and graceful degradation.
"""

import grpc
import logging
import time
from enum import Enum
from typing import Optional, Any
from datetime import datetime, timedelta
from dataclasses import dataclass


logger = logging.getLogger(__name__)


class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Stop requests, failing fast
    HALF_OPEN = "half_open"  # Testing if service recovered


@dataclass
class CircuitBreakerConfig:
    """Circuit breaker configuration."""
    failure_threshold: int = 5
    recovery_timeout: float = 30.0
    half_open_attempts: int = 2


class CircuitBreaker:
    """Circuit breaker pattern implementation."""

    def __init__(self, config: CircuitBreakerConfig = None):
        self.config = config or CircuitBreakerConfig()
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time = None

    def call(self, func, *args, **kwargs):
        """Execute function with circuit breaker protection."""
        if self.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitState.HALF_OPEN
                self.success_count = 0
                logger.info("Circuit breaker: HALF_OPEN (attempting recovery)")
            else:
                raise Exception("Circuit breaker OPEN - service unavailable")

        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure()
            raise

    def _on_success(self):
        """Handle successful call."""
        self.failure_count = 0
        
        if self.state == CircuitState.HALF_OPEN:
            self.success_count += 1
            if self.success_count >= self.config.half_open_attempts:
                self.state = CircuitState.CLOSED
                logger.info("Circuit breaker: CLOSED (recovered)")
        
        logger.debug(f"Circuit breaker success (state: {self.state.value})")

    def _on_failure(self):
        """Handle failed call."""
        self.failure_count += 1
        self.last_failure_time = datetime.utcnow()
        
        if self.state == CircuitState.HALF_OPEN:
            self.state = CircuitState.OPEN
            logger.warning("Circuit breaker: OPEN (recovery failed)")
        elif self.failure_count >= self.config.failure_threshold:
            self.state = CircuitState.OPEN
            logger.warning(f"Circuit breaker: OPEN (threshold {self.config.failure_threshold} reached)")

    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt reset."""
        if not self.last_failure_time:
            return True
        
        elapsed = (datetime.utcnow() - self.last_failure_time).total_seconds()
        return elapsed >= self.config.recovery_timeout

    def get_state(self) -> dict:
        """Get circuit breaker state info."""
        return {
            "state": self.state.value,
            "failure_count": self.failure_count,
            "success_count": self.success_count,
            "last_failure": self.last_failure_time,
        }


class ExponentialBackoffRetry:
    """Exponential backoff retry strategy."""

    def __init__(
        self,
        max_attempts: int = 3,
        base_delay: float = 1.0,
        multiplier: float = 2.0,
        max_delay: float = 32.0,
    ):
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.multiplier = multiplier
        self.max_delay = max_delay

    def call(self, func, *args, **kwargs):
        """Execute function with exponential backoff retry."""
        last_exception = None
        
        for attempt in range(self.max_attempts):
            try:
                return func(*args, **kwargs)
            except grpc.RpcError as e:
                last_exception = e
                
                # Only retry on specific errors
                if not self._is_retryable(e):
                    raise
                
                if attempt < self.max_attempts - 1:
                    delay = min(
                        self.base_delay * (self.multiplier ** attempt),
                        self.max_delay
                    )
                    logger.warning(
                        f"Retry attempt {attempt + 1}/{self.max_attempts} "
                        f"after {delay}s (error: {e.code})"
                    )
                    time.sleep(delay)
            except Exception as e:
                logger.error(f"Non-retryable error: {e}")
                raise

        if last_exception:
            raise last_exception

    @staticmethod
    def _is_retryable(error: grpc.RpcError) -> bool:
        """Check if error is retryable."""
        retryable_codes = [
            grpc.StatusCode.UNAVAILABLE,
            grpc.StatusCode.DEADLINE_EXCEEDED,
            grpc.StatusCode.RESOURCE_EXHAUSTED,
        ]
        return error.code() in retryable_codes


class ResilientGrpcClient:
    """gRPC client with resilience patterns."""

    def __init__(
        self,
        target: str,
        circuit_breaker_config: CircuitBreakerConfig = None,
        retry_config: dict = None,
    ):
        self.target = target
        self.channel = None
        self.circuit_breaker = CircuitBreaker(circuit_breaker_config)
        self.retry = ExponentialBackoffRetry(**(retry_config or {}))
        
        logger.info(f"Initializing gRPC client for {target}")

    def create_channel(self) -> grpc.aio.Channel:
        """Create async gRPC channel."""
        if not self.channel:
            self.channel = grpc.aio.secure_channel(
                self.target,
                grpc.ssl_channel_credentials(),
            )
        return self.channel

    def call_with_resilience(self, func, *args, **kwargs) -> Optional[Any]:
        """Call function with full resilience (circuit breaker + retry)."""
        try:
            # First pass through circuit breaker
            return self.circuit_breaker.call(
                # Then apply retry logic
                lambda: self.retry.call(func, *args, **kwargs)
            )
        except Exception as e:
            logger.error(f"gRPC call failed after all retries: {e}")
            # Graceful degradation - return None instead of crashing
            return None

    async def close(self):
        """Close gRPC channel."""
        if self.channel:
            await self.channel.close()

    def get_health(self) -> dict:
        """Get client health status."""
        return {
            "target": self.target,
            "circuit_breaker": self.circuit_breaker.get_state(),
            "channel_ready": self.channel is not None,
        }


class GrpcClientPool:
    """Connection pool for multiple gRPC clients."""

    def __init__(self):
        self.clients: dict = {}

    def get_client(
        self,
        target: str,
        **kwargs
    ) -> ResilientGrpcClient:
        """Get or create client for target."""
        if target not in self.clients:
            self.clients[target] = ResilientGrpcClient(target, **kwargs)
        return self.clients[target]

    async def close_all(self):
        """Close all clients."""
        for client in self.clients.values():
            await client.close()
        self.clients.clear()

    def get_stats(self) -> dict:
        """Get pool statistics."""
        return {
            "total_clients": len(self.clients),
            "clients": {
                target: client.get_health()
                for target, client in self.clients.items()
            }
        }

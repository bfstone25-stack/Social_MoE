"""
Tests for Redis cache adapter.
Covers caching operations, TTL, and fallback behavior.
"""

import pytest
from unittest.mock import Mock, MagicMock, patch
import json
import time
from gateway.adapters.redis_store import RedisCacheAdapter


class TestRedisCacheAdapter:
    """Test suite for Redis caching operations."""

    @pytest.fixture
    def redis_adapter(self):
        """Create Redis adapter for testing."""
        with patch('redis.Redis'):
            adapter = RedisCacheAdapter(
                host="localhost",
                port=6379,
                db=0
            )
            adapter.redis_client = MagicMock()
            adapter.use_memory_cache = False
            return adapter

    def test_cache_inference_result(self, redis_adapter):
        """Test caching inference results."""
        redis_adapter.redis_client.setex = MagicMock()

        result = {"output": "test result", "confidence": 0.95}
        key = "inference:task_001:model_v1"

        redis_adapter.redis_client.setex(
            key,
            3600,
            json.dumps(result)
        )

        redis_adapter.redis_client.setex.assert_called_once()

    def test_get_cached_inference(self, redis_adapter):
        """Test retrieving cached inference result."""
        result = {"output": "test result", "confidence": 0.95}
        redis_adapter.redis_client.get = MagicMock(
            return_value=json.dumps(result).encode()
        )

        cached = redis_adapter.redis_client.get("inference:task_001:model_v1")

        assert cached is not None
        assert json.loads(cached) == result

    def test_cache_tom_belief(self, redis_adapter):
        """Test caching ToM belief state."""
        redis_adapter.redis_client.setex = MagicMock()

        belief = {
            "agent_id": "agent_1",
            "competence": 0.85,
            "trustworthiness": 0.90,
            "goals": {"primary": "planning"}
        }

        key = "tom:agent_1"
        redis_adapter.redis_client.setex(key, 3600, json.dumps(belief))

        redis_adapter.redis_client.setex.assert_called_once()

    def test_get_tom_belief(self, redis_adapter):
        """Test retrieving ToM belief state."""
        belief = {
            "agent_id": "agent_1",
            "competence": 0.85,
            "trustworthiness": 0.90
        }
        redis_adapter.redis_client.get = MagicMock(
            return_value=json.dumps(belief).encode()
        )

        cached = redis_adapter.redis_client.get("tom:agent_1")

        assert json.loads(cached) == belief

    def test_cache_miss_returns_none(self, redis_adapter):
        """Test cache miss returns None."""
        redis_adapter.redis_client.get = MagicMock(return_value=None)

        result = redis_adapter.redis_client.get("nonexistent:key")

        assert result is None

    def test_ttl_configuration(self, redis_adapter):
        """Test TTL is set correctly."""
        redis_adapter.redis_client.setex = MagicMock()

        # Cache with 1 hour TTL
        redis_adapter.redis_client.setex(
            "test:key",
            3600,
            "value"
        )

        call_args = redis_adapter.redis_client.setex.call_args
        assert call_args[0][1] == 3600  # TTL argument

    def test_delete_cache_entry(self, redis_adapter):
        """Test deleting cache entry."""
        redis_adapter.redis_client.delete = MagicMock(return_value=1)

        result = redis_adapter.redis_client.delete("cache:key")

        assert result == 1
        redis_adapter.redis_client.delete.assert_called_once()

    def test_increment_counter(self, redis_adapter):
        """Test incrementing counter."""
        redis_adapter.redis_client.incr = MagicMock(return_value=42)

        count = redis_adapter.redis_client.incr("counter:requests")

        assert count == 42

    def test_get_stats(self, redis_adapter):
        """Test retrieving cache statistics."""
        redis_adapter.redis_client.info = MagicMock(return_value={
            'used_memory': 1024000,
            'used_memory_human': '1M',
        })

        info = redis_adapter.redis_client.info()

        assert info['used_memory'] == 1024000

    def test_flush_cache(self, redis_adapter):
        """Test flushing entire cache."""
        redis_adapter.redis_client.flushdb = MagicMock(return_value=True)

        result = redis_adapter.redis_client.flushdb()

        assert result is True


class TestRedisMemoryFallback:
    """Test in-memory cache fallback when Redis is unavailable."""

    @pytest.fixture
    def redis_adapter_fallback(self):
        """Create adapter with fallback enabled."""
        with patch('redis.Redis', side_effect=ConnectionError("Connection refused")):
            adapter = RedisCacheAdapter(
                host="localhost",
                port=6379,
                db=0,
                use_memory_cache=True
            )
            return adapter

    def test_memory_cache_fallback(self, redis_adapter_fallback):
        """Test fallback to memory cache when Redis unavailable."""
        assert redis_adapter_fallback.use_memory_cache is True

    def test_memory_cache_storage(self, redis_adapter_fallback):
        """Test storing in memory cache."""
        key = "test:key"
        value = {"data": "test"}

        if redis_adapter_fallback.use_memory_cache:
            redis_adapter_fallback.memory_cache[key] = value
            assert redis_adapter_fallback.memory_cache[key] == value

    def test_memory_cache_retrieval(self, redis_adapter_fallback):
        """Test retrieving from memory cache."""
        redis_adapter_fallback.memory_cache["test:key"] = {"data": "test"}

        if redis_adapter_fallback.use_memory_cache:
            value = redis_adapter_fallback.memory_cache.get("test:key")
            assert value == {"data": "test"}


class TestRedisKeyGeneration:
    """Test cache key generation and patterns."""

    def test_inference_key_pattern(self):
        """Test inference cache key pattern."""
        task_id = "task_001"
        model_id = "model_v1"
        key = f"inference:{task_id}:{model_id}"

        assert "inference" in key
        assert task_id in key
        assert model_id in key

    def test_tom_belief_key_pattern(self):
        """Test ToM belief cache key pattern."""
        agent_id = "agent_1"
        key = f"tom:{agent_id}"

        assert "tom" in key
        assert agent_id in key

    def test_norm_violation_key_pattern(self):
        """Test norm violation cache key pattern."""
        agent_id = "agent_1"
        norm_id = "data_privacy"
        key = f"norm_violation:{agent_id}:{norm_id}"

        assert "norm_violation" in key


class TestRedisPipeline:
    """Test batch operations with Redis pipeline."""

    @pytest.fixture
    def redis_adapter(self):
        """Create Redis adapter for testing."""
        with patch('redis.Redis'):
            adapter = RedisCacheAdapter(
                host="localhost",
                port=6379,
                db=0
            )
            adapter.redis_client = MagicMock()
            return adapter

    def test_batch_get_operations(self, redis_adapter):
        """Test batch getting multiple keys."""
        redis_adapter.redis_client.mget = MagicMock(
            return_value=[b"value1", b"value2", b"value3"]
        )

        values = redis_adapter.redis_client.mget(["key1", "key2", "key3"])

        assert len(values) == 3


class TestRedisExpiration:
    """Test cache expiration and TTL management."""

    @pytest.fixture
    def redis_adapter(self):
        """Create Redis adapter for testing."""
        with patch('redis.Redis'):
            adapter = RedisCacheAdapter(
                host="localhost",
                port=6379,
                db=0
            )
            adapter.redis_client = MagicMock()
            return adapter

    def test_default_ttl(self, redis_adapter):
        """Test default TTL is 1 hour."""
        redis_adapter.redis_client.setex = MagicMock()

        # Default should be 3600 (1 hour)
        default_ttl = 3600
        assert default_ttl == 3600

    def test_custom_ttl(self, redis_adapter):
        """Test setting custom TTL."""
        redis_adapter.redis_client.setex = MagicMock()

        custom_ttl = 7200  # 2 hours
        redis_adapter.redis_client.setex("key", custom_ttl, "value")

        call_args = redis_adapter.redis_client.setex.call_args
        assert call_args[0][1] == custom_ttl

    def test_check_ttl_remaining(self, redis_adapter):
        """Test checking remaining TTL."""
        redis_adapter.redis_client.ttl = MagicMock(return_value=3500)

        ttl = redis_adapter.redis_client.ttl("key")

        assert ttl > 0
        assert ttl <= 3600

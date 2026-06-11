"""
Redis cache adapter for Social-MoE.
Handles result caching and ToM state caching.
"""

import redis
import json
import logging
import hashlib
from typing import Optional, Any, Dict
from common.config import get_config


logger = logging.getLogger(__name__)


class RedisCacheAdapter:
    """Redis-based caching for inference results and state."""

    def __init__(self, host: str = None, port: int = None, db: int = None, use_memory_cache: bool = False):
        self.config = get_config().cache
        self.ttl = self.config.ttl_seconds
        self.memory_cache: Dict[str, Any] = {}

        _host = host or self.config.host
        _port = port or self.config.port
        _db = db if db is not None else self.config.db

        if use_memory_cache:
            self.use_memory_cache = True
            self.redis_client = None
            return

        try:
            self.redis_client = redis.Redis(
                host=_host,
                port=_port,
                db=_db,
                decode_responses=True,
                socket_connect_timeout=5,
            )
            self.redis_client.ping()
            self.use_memory_cache = False
            logger.info("Redis cache connected")
        except Exception as e:
            logger.warning(f"Failed to connect to Redis: {e}. Using in-memory cache.")
            self.redis_client = None
            self.use_memory_cache = True

    def _make_key(self, *args, **kwargs) -> str:
        """Generate cache key from arguments."""
        key_data = json.dumps({
            "args": args,
            "kwargs": kwargs,
        }, sort_keys=True, default=str)
        return hashlib.sha256(key_data.encode()).hexdigest()

    def get(self, key: str) -> Optional[Any]:
        """Get value from cache."""
        try:
            if self.redis_client:
                value = self.redis_client.get(key)
                if value:
                    logger.debug(f"Cache hit: {key}")
                    return json.loads(value)
            else:
                if key in self._in_memory_cache:
                    logger.debug(f"In-memory cache hit: {key}")
                    return self._in_memory_cache[key]
        except Exception as e:
            logger.warning(f"Cache get error: {e}")
        
        return None

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """Set value in cache."""
        ttl = ttl or self.ttl
        try:
            if self.redis_client:
                self.redis_client.setex(
                    key,
                    ttl,
                    json.dumps(value, default=str),
                )
                logger.debug(f"Cache set: {key} (TTL: {ttl}s)")
            else:
                self._in_memory_cache[key] = value
                logger.debug(f"In-memory cache set: {key}")
            return True
        except Exception as e:
            logger.warning(f"Cache set error: {e}")
            return False

    def delete(self, key: str) -> bool:
        """Delete key from cache."""
        try:
            if self.redis_client:
                self.redis_client.delete(key)
                logger.debug(f"Cache deleted: {key}")
            else:
                self._in_memory_cache.pop(key, None)
                logger.debug(f"In-memory cache deleted: {key}")
            return True
        except Exception as e:
            logger.warning(f"Cache delete error: {e}")
            return False

    def clear(self) -> bool:
        """Clear all cache."""
        try:
            if self.redis_client:
                self.redis_client.flushdb()
                logger.info("Redis cache cleared")
            else:
                self._in_memory_cache.clear()
                logger.info("In-memory cache cleared")
            return True
        except Exception as e:
            logger.warning(f"Cache clear error: {e}")
            return False

    def cache_inference(self, image_id: str, question: str, response: Dict) -> str:
        """Cache inference result with automatic key generation."""
        key = self._make_key("inference", image_id, question)
        self.set(key, response)
        return key

    def get_inference(self, image_id: str, question: str) -> Optional[Dict]:
        """Retrieve cached inference result."""
        key = self._make_key("inference", image_id, question)
        return self.get(key)

    def cache_tom_belief(self, agent_id: str, subject_id: str, belief: Dict) -> str:
        """Cache Theory-of-Mind belief state."""
        key = self._make_key("tom_belief", agent_id, subject_id)
        self.set(key, belief, ttl=600)  # 10 min TTL for beliefs
        return key

    def get_tom_belief(self, agent_id: str, subject_id: str) -> Optional[Dict]:
        """Retrieve cached ToM belief."""
        key = self._make_key("tom_belief", agent_id, subject_id)
        return self.get(key)

    def increment_counter(self, key: str, increment: int = 1) -> int:
        """Increment a counter value."""
        try:
            if self.redis_client:
                return self.redis_client.incrby(key, increment)
            else:
                self._in_memory_cache[key] = self._in_memory_cache.get(key, 0) + increment
                return self._in_memory_cache[key]
        except Exception as e:
            logger.warning(f"Counter increment error: {e}")
            return -1

    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        try:
            if self.redis_client:
                info = self.redis_client.info()
                return {
                    "type": "redis",
                    "used_memory": info.get("used_memory_human"),
                    "connected_clients": info.get("connected_clients"),
                    "expired_keys": info.get("expired_keys"),
                }
            else:
                return {
                    "type": "in-memory",
                    "size": len(self._in_memory_cache),
                    "keys": list(self._in_memory_cache.keys())[:10],  # First 10 keys
                }
        except Exception as e:
            logger.warning(f"Cache stats error: {e}")
            return {"error": str(e)}

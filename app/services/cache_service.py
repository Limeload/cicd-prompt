"""
Cache Service - Reduces redundant LLM calls and API costs.
Implements in-memory cache with optional Redis support for distributed caching.
"""
import hashlib
import json
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
import pickle


class CacheEntry:
    """Cache entry with TTL support."""

    def __init__(self, value: Any, ttl_seconds: int = 3600):
        self.value = value
        self.created_at = datetime.now()
        self.ttl_seconds = ttl_seconds

    def is_expired(self) -> bool:
        """Check if cache entry has expired."""
        if self.ttl_seconds is None:
            return False
        return datetime.now() - self.created_at > timedelta(seconds=self.ttl_seconds)


class InMemoryCache:
    """Simple in-memory cache with TTL support."""

    def __init__(self, max_size: int = 1000):
        self.cache: Dict[str, CacheEntry] = {}
        self.max_size = max_size
        self.hit_count = 0
        self.miss_count = 0

    def _get_cache_key(self, *args, **kwargs) -> str:
        """Generate cache key from arguments."""
        key_data = json.dumps({
            "args": args,
            "kwargs": kwargs
        }, sort_keys=True, default=str)
        return hashlib.sha256(key_data.encode()).hexdigest()

    def get(self, *args, **kwargs) -> Optional[Any]:
        """Get value from cache."""
        key = self._get_cache_key(*args, **kwargs)

        if key in self.cache:
            entry = self.cache[key]
            if not entry.is_expired():
                self.hit_count += 1
                return entry.value
            else:
                # Remove expired entry
                del self.cache[key]

        self.miss_count += 1
        return None

    def set(self, value: Any, ttl_seconds: int = 3600, *args, **kwargs) -> None:
        """Set value in cache."""
        key = self._get_cache_key(*args, **kwargs)

        # Simple eviction: remove oldest entry if cache is full
        if len(self.cache) >= self.max_size:
            oldest_key = min(
                self.cache.keys(),
                key=lambda k: self.cache[k].created_at
            )
            del self.cache[oldest_key]

        self.cache[key] = CacheEntry(value, ttl_seconds)

    def clear(self) -> None:
        """Clear all cache entries."""
        self.cache.clear()

    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        total_requests = self.hit_count + self.miss_count
        hit_rate = (self.hit_count / total_requests * 100) if total_requests > 0 else 0.0

        return {
            "size": len(self.cache),
            "max_size": self.max_size,
            "hits": self.hit_count,
            "misses": self.miss_count,
            "total_requests": total_requests,
            "hit_rate_percent": hit_rate
        }


class CacheService:
    """
    Service for managing LLM response caching.

    Reduces redundant API calls by caching:
    - LLM judge evaluations for same input/output pairs
    - Meta-prompt generations for similar failure patterns
    - Prompt execution results for deterministic inputs
    """

    def __init__(self, use_redis: bool = False):
        """Initialize cache service."""
        self.in_memory_cache = InMemoryCache(max_size=1000)
        self.use_redis = use_redis
        self.redis_client = None

        if use_redis:
            try:
                import redis
                self.redis_client = redis.Redis(host='localhost', port=6379, db=0)
                self.redis_client.ping()
            except Exception as e:
                print(f"Warning: Redis not available, falling back to in-memory cache: {e}")
                self.use_redis = False

    def cache_judge_evaluation(
        self,
        input_data: Dict[str, Any],
        expected_output: str,
        actual_output: str,
        result: Dict[str, Any],
        ttl_seconds: int = 86400  # 24 hours
    ) -> None:
        """
        Cache LLM judge evaluation result.

        Args:
            input_data: Input to the prompt
            expected_output: Expected/golden output
            actual_output: Actual output from the prompt
            result: Judge evaluation result
            ttl_seconds: Time to live for cache entry
        """
        self.in_memory_cache.set(
            result,
            ttl_seconds,
            "judge_eval",
            json.dumps(input_data, sort_keys=True, default=str),
            expected_output,
            actual_output
        )

    def get_cached_judge_evaluation(
        self,
        input_data: Dict[str, Any],
        expected_output: str,
        actual_output: str
    ) -> Optional[Dict[str, Any]]:
        """
        Retrieve cached judge evaluation result.

        Args:
            input_data: Input to the prompt
            expected_output: Expected/golden output
            actual_output: Actual output from the prompt

        Returns:
            Cached evaluation result or None if not found/expired
        """
        return self.in_memory_cache.get(
            "judge_eval",
            json.dumps(input_data, sort_keys=True, default=str),
            expected_output,
            actual_output
        )

    def cache_prompt_execution(
        self,
        template_string: str,
        inputs: Dict[str, Any],
        output: str,
        ttl_seconds: int = 3600  # 1 hour
    ) -> None:
        """
        Cache prompt execution result.

        Args:
            template_string: The prompt template
            inputs: Input variables
            output: Generated output
            ttl_seconds: Time to live for cache entry
        """
        self.in_memory_cache.set(
            output,
            ttl_seconds,
            "prompt_exec",
            template_string,
            json.dumps(inputs, sort_keys=True, default=str)
        )

    def get_cached_prompt_execution(
        self,
        template_string: str,
        inputs: Dict[str, Any]
    ) -> Optional[str]:
        """
        Retrieve cached prompt execution result.

        Args:
            template_string: The prompt template
            inputs: Input variables

        Returns:
            Cached output or None if not found/expired
        """
        return self.in_memory_cache.get(
            "prompt_exec",
            template_string,
            json.dumps(inputs, sort_keys=True, default=str)
        )

    def cache_meta_prompt_generation(
        self,
        failure_pattern_hash: str,
        improvement_result: Dict[str, Any],
        ttl_seconds: int = 86400  # 24 hours
    ) -> None:
        """
        Cache meta-prompt improvement generation result.

        Args:
            failure_pattern_hash: Hash of failure pattern
            improvement_result: Generated improvement result
            ttl_seconds: Time to live for cache entry
        """
        self.in_memory_cache.set(
            improvement_result,
            ttl_seconds,
            "meta_prompt",
            failure_pattern_hash
        )

    def get_cached_meta_prompt_generation(
        self,
        failure_pattern_hash: str
    ) -> Optional[Dict[str, Any]]:
        """
        Retrieve cached meta-prompt improvement generation.

        Args:
            failure_pattern_hash: Hash of failure pattern

        Returns:
            Cached improvement result or None if not found/expired
        """
        return self.in_memory_cache.get(
            "meta_prompt",
            failure_pattern_hash
        )

    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return {
            "in_memory_cache": self.in_memory_cache.get_stats(),
            "redis_enabled": self.use_redis
        }

    def clear_all(self) -> None:
        """Clear all caches."""
        self.in_memory_cache.clear()

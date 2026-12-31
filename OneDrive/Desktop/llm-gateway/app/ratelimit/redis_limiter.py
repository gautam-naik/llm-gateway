import time
from typing import Tuple, Dict, Any, Optional
import structlog
from app.db.redis import redis_manager

logger = structlog.get_logger()

class RateLimitExceeded(Exception):
    def __init__(self, limit: int, remaining: int, reset_seconds: int):
        self.limit = limit
        self.remaining = remaining
        self.reset_seconds = reset_seconds
        super().__init__(f"Rate limit exceeded: {limit} requests per minute.")

class DistributedRateLimiter:
    """
    Production-grade Sliding Window Rate Limiter powered by Redis Sorted Sets (ZSET).
    Tracks requests per minute (RPM) per API Key atomically.
    """
    def __init__(self, default_rpm: int = 10, window_seconds: int = 60):
        self.default_rpm = default_rpm
        self.window_seconds = window_seconds
        self.prefix = "gateway:ratelimit:req"

    async def check_rate_limit(
        self,
        identifier: str,
        limit_rpm: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Evaluates whether the client request is permitted under the sliding window.
        Returns rate limit metadata headers or raises RateLimitExceeded.
        """
        client = await redis_manager.get_client()
        limit = limit_rpm or self.default_rpm

        # If Redis is offline, fail-open gracefully (allow request with warning)
        if not client:
            logger.warn("redis_offline_rate_limiter_bypassed")
            return {
                "allowed": True,
                "limit": limit,
                "remaining": limit - 1,
                "reset_seconds": self.window_seconds
            }

        key = f"{self.prefix}:{identifier}"
        now = time.time()
        window_start = now - self.window_seconds

        try:
            # Atomic Pipeline: Remove old entries, add current timestamp, count active window
            pipe = client.pipeline()
            pipe.zremrangebyscore(key, 0, window_start) # Clean expired entries
            pipe.zcard(key)                             # Count current requests in window
            pipe.zadd(key, {str(now): now})             # Add current request
            pipe.expire(key, self.window_seconds + 5)    # Set TTL for auto-cleanup
            
            results = await pipe.execute()
            current_count = results[1] # Request count before this request

            remaining = max(0, limit - (current_count + 1))
            reset_seconds = self.window_seconds

            if current_count >= limit:
                # Over limit -> Block!
                logger.warn(
                    "rate_limit_exceeded",
                    identifier=identifier,
                    count=current_count + 1,
                    limit=limit
                )
                raise RateLimitExceeded(
                    limit=limit,
                    remaining=0,
                    reset_seconds=reset_seconds
                )

            logger.info(
                "rate_limit_passed",
                identifier=identifier,
                used=current_count + 1,
                remaining=remaining,
                limit=limit
            )

            return {
                "allowed": True,
                "limit": limit,
                "remaining": remaining,
                "reset_seconds": reset_seconds
            }

        except RateLimitExceeded:
            raise
        except Exception as e:
            logger.error("rate_limiter_redis_error", error=str(e))
            # Fail-open policy on unexpected Redis errors
            return {
                "allowed": True,
                "limit": limit,
                "remaining": 1,
                "reset_seconds": self.window_seconds
            }

rate_limiter = DistributedRateLimiter(default_rpm=10, window_seconds=60)

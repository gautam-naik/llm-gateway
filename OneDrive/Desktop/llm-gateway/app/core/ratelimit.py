import time
from app.db.redis import redis_client

class SlidingWindowRateLimiter:
    def __init__(self, requests_limit: int = 10, window_seconds: int = 60):
        self.requests_limit = requests_limit
        self.window_seconds = window_seconds

    async def is_rate_limited(self, tenant_id: str) -> dict:
        if not redis_client:
            return {"is_limited": False, "limit": self.requests_limit, "remaining": self.requests_limit, "reset_seconds": 0}

        try:
            key = f"rate_limit:{tenant_id}"
            now = time.time()
            window_start = now - self.window_seconds

            pipe = redis_client.pipeline()
            pipe.zremrangebyscore(key, 0, window_start)
            pipe.zcard(key)
            results = await pipe.execute()
            current_count = results[1]

            if current_count >= self.requests_limit:
                return {
                    "is_limited": True,
                    "limit": self.requests_limit,
                    "remaining": 0,
                    "reset_seconds": self.window_seconds
                }

            pipe = redis_client.pipeline()
            pipe.zadd(key, {f"{now}:{current_count}": now})
            pipe.expire(key, self.window_seconds)
            await pipe.execute()

            return {
                "is_limited": False,
                "limit": self.requests_limit,
                "remaining": max(0, self.requests_limit - (current_count + 1)),
                "reset_seconds": self.window_seconds
            }
        except Exception as e:
            print(f"[RATE_LIMIT] Redis check error: {e}")
            return {"is_limited": False, "limit": self.requests_limit, "remaining": self.requests_limit, "reset_seconds": 0}

rate_limiter = SlidingWindowRateLimiter()

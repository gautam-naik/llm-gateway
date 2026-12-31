import os
import structlog
import redis.asyncio as aioredis
from typing import Optional
from dotenv import load_dotenv

# Ensure .env is loaded before reading variables
load_dotenv()
logger = structlog.get_logger()

class RedisClient:
    _instance: Optional["RedisClient"] = None
    _redis: Optional[aioredis.Redis] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(RedisClient, cls).__new__(cls)
        return cls._instance

    async def get_client(self) -> Optional[aioredis.Redis]:
        redis_url = os.getenv("REDIS_URL", "")
        if not redis_url:
            logger.warn("redis_url_missing", msg="REDIS_URL not configured.")
            return None

        if self._redis is None:
            try:
                self._redis = aioredis.from_url(
                    redis_url,
                    encoding="utf-8",
                    decode_responses=True,
                    socket_timeout=5.0,
                    socket_connect_timeout=5.0
                )
                await self._redis.ping()
                logger.info("redis_connected_successfully")
            except Exception as e:
                logger.error("redis_connection_failed", error=str(e))
                self._redis = None
                return None
        return self._redis

    async def close(self):
        if self._redis:
            await self._redis.aclose()
            self._redis = None
            logger.info("redis_connection_closed")

redis_manager = RedisClient()

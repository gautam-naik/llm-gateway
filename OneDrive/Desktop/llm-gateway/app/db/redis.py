import os
from dotenv import load_dotenv
import redis.asyncio as aioredis

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "")

try:
    if REDIS_URL:
        redis_client = aioredis.from_url(REDIS_URL, decode_responses=True)
    else:
        redis_client = None
except Exception as e:
    print(f"Warning: Redis initialization error: {e}")
    redis_client = None

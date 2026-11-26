"""
Rate limiting (tiêu chí 7).

Yêu cầu:
  • Mỗi API key tối đa RATE_LIMIT_PER_MINUTE request trong 60 giây (sliding window)
  • Vượt giới hạn → HTTP 429, nên kèm header Retry-After
  • State lưu trong Redis để mọi worker / instance dùng chung và vẫn còn sau khi
    restart agent (script chấm sẽ restart agent để kiểm tra)
"""

import hashlib
import math
import time
import uuid

from fastapi import HTTPException
from redis.exceptions import RedisError

from app.config import settings
from app.redis_client import r

_SLIDING_WINDOW = """
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
redis.call('ZREMRANGEBYSCORE', KEYS[1], 0, now - window)
local count = redis.call('ZCARD', KEYS[1])
if count >= limit then
    local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    local retry = math.max(1, math.ceil((tonumber(oldest[2]) + window - now) / 1000))
    return {0, retry}
end
redis.call('ZADD', KEYS[1], now, ARGV[4])
redis.call('EXPIRE', KEYS[1], math.ceil(window / 1000))
return {1, 0}
"""


def check_rate_limit(key: str) -> None:
    now_ms = time.time_ns() // 1_000_000
    redis_key = f"agent:rate:{hashlib.sha256(key.encode()).hexdigest()}"
    try:
        allowed, retry_after = r.eval(
            _SLIDING_WINDOW,
            1,
            redis_key,
            now_ms,
            60_000,
            settings.rate_limit_per_minute,
            f"{now_ms}:{uuid.uuid4().hex}",
        )
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Rate limit service unavailable") from exc

    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(max(1, math.ceil(float(retry_after))))},
        )

"""
Cost guard (tiêu chí 8).

Yêu cầu:
  • Cộng dồn chi phí LLM (tính theo token) vào Redis
  • Tổng chi phí vượt DAILY_BUDGET_USD (hoặc MONTHLY_BUDGET_USD) → HTTP 402
"""

from datetime import datetime, time, timezone

from fastapi import HTTPException
from redis.exceptions import RedisError

from app.config import settings
from app.redis_client import r

# Giá USD / 1K tokens (tham khảo gpt-4o-mini)
PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006


def _daily_key_and_ttl() -> tuple[str, int]:
    now = datetime.now(timezone.utc)
    tomorrow = datetime.combine(now.date(), time.min, tzinfo=timezone.utc).timestamp() + 86400
    return f"agent:cost:daily:{now.date().isoformat()}", max(1, int(tomorrow - now.timestamp()))


def check_budget() -> None:
    """Gọi TRƯỚC khi gọi LLM. Hết budget → raise HTTPException(status_code=402)."""
    key, _ = _daily_key_and_ttl()
    try:
        spent = float(r.get(key) or 0)
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Cost guard service unavailable") from exc
    if spent >= settings.daily_budget_usd:
        raise HTTPException(status_code=402, detail="Daily budget exceeded")


def record_cost(input_tokens: int, output_tokens: int) -> float:
    """Gọi SAU khi gọi LLM. Cộng chi phí của request vào tổng, trả về chi phí request."""
    cost = (
        max(0, input_tokens) * PRICE_INPUT_PER_1K
        + max(0, output_tokens) * PRICE_OUTPUT_PER_1K
    ) / 1000
    key, ttl = _daily_key_and_ttl()
    try:
        pipe = r.pipeline()
        pipe.incrbyfloat(key, cost)
        pipe.expire(key, ttl)
        pipe.execute()
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Cost guard service unavailable") from exc
    return cost

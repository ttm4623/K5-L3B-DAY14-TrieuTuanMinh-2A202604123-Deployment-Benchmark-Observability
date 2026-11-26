"""
Cost Guard — Bảo Vệ Budget LLM

Mục tiêu: Tránh bill bất ngờ từ LLM API.
- Đếm tokens đã dùng mỗi ngày
- Cảnh báo khi gần hết budget
- Block khi vượt budget

Trong production: lưu trong Redis/DB, không phải in-memory.
"""
import math
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from fastapi import HTTPException

logger = logging.getLogger(__name__)


def _utc_today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


# Giá token (tham khảo, thay đổi theo model)
PRICE_PER_1K_INPUT_TOKENS = 0.00015   # GPT-4o-mini: $0.15/1M input
PRICE_PER_1K_OUTPUT_TOKENS = 0.0006   # GPT-4o-mini: $0.60/1M output


@dataclass
class UsageRecord:
    user_id: str
    input_tokens: int = 0
    output_tokens: int = 0
    request_count: int = 0
    day: str = field(default_factory=_utc_today)

    @property
    def total_cost_usd(self) -> float:
        input_cost = (self.input_tokens / 1000) * PRICE_PER_1K_INPUT_TOKENS
        output_cost = (self.output_tokens / 1000) * PRICE_PER_1K_OUTPUT_TOKENS
        return round(input_cost + output_cost, 6)


class CostGuard:
    def __init__(
        self,
        daily_budget_usd: float = 1.0,       # $1/ngày per user
        global_daily_budget_usd: float = 10.0, # $10/ngày tổng cộng
        warn_at_pct: float = 0.8,              # Cảnh báo khi dùng 80%
    ):
        self.daily_budget_usd = daily_budget_usd
        self.global_daily_budget_usd = global_daily_budget_usd
        self.warn_at_pct = warn_at_pct
        self._records: dict[str, UsageRecord] = {}
        self._global_today = _utc_today()
        self._global_cost = 0.0

    @staticmethod
    def estimate_cost_usd(input_tokens: int, output_tokens: int) -> float:
        """Estimate the maximum cost of a request before calling the model."""
        if input_tokens < 0 or output_tokens < 0:
            raise ValueError("Token estimates must be non-negative")
        return (
            input_tokens / 1000 * PRICE_PER_1K_INPUT_TOKENS
            + output_tokens / 1000 * PRICE_PER_1K_OUTPUT_TOKENS
        )

    def _reset_global_day_if_needed(self) -> None:
        today = _utc_today()
        if self._global_today != today:
            self._global_today = today
            self._global_cost = 0.0

    def _get_record(self, user_id: str) -> UsageRecord:
        today = _utc_today()
        record = self._records.get(user_id)
        if not record or record.day != today:
            self._records[user_id] = UsageRecord(user_id=user_id, day=today)
        return self._records[user_id]

    def check_budget(self, user_id: str, estimated_cost_usd: float = 0.0) -> None:
        """
        Kiểm tra chi phí dự kiến trước khi gọi LLM.
        Raise 402 nếu vượt budget người dùng, 503 nếu vượt budget toàn hệ thống.
        """
        if not math.isfinite(estimated_cost_usd) or estimated_cost_usd < 0:
            raise ValueError("estimated_cost_usd must be a finite non-negative number")

        self._reset_global_day_if_needed()
        record = self._get_record(user_id)
        projected_user_cost = record.total_cost_usd + estimated_cost_usd
        projected_global_cost = self._global_cost + estimated_cost_usd

        if projected_global_cost >= self.global_daily_budget_usd:
            logger.critical(f"GLOBAL BUDGET LIMIT: ${projected_global_cost:.4f}")
            raise HTTPException(
                status_code=503,
                detail="Service temporarily unavailable due to budget limits. Try again tomorrow.",
            )

        if projected_user_cost >= self.daily_budget_usd:
            raise HTTPException(
                status_code=402,  # Payment Required
                detail={
                    "error": "Daily budget would be exceeded",
                    "used_usd": record.total_cost_usd,
                    "estimated_usd": round(estimated_cost_usd, 6),
                    "budget_usd": self.daily_budget_usd,
                    "resets_at": "midnight UTC",
                },
            )

        if projected_user_cost >= self.daily_budget_usd * self.warn_at_pct:
            logger.warning(
                f"User {user_id} projected at "
                f"{projected_user_cost/self.daily_budget_usd*100:.0f}% budget"
            )

    def record_usage(
        self, user_id: str, input_tokens: int, output_tokens: int
    ) -> UsageRecord:
        """Ghi nhận usage sau khi gọi LLM xong."""
        self._reset_global_day_if_needed()
        record = self._get_record(user_id)
        record.input_tokens += input_tokens
        record.output_tokens += output_tokens
        record.request_count += 1

        self._global_cost += self.estimate_cost_usd(input_tokens, output_tokens)

        logger.info(
            f"Usage: user={user_id} req={record.request_count} "
            f"cost=${record.total_cost_usd:.4f}/{self.daily_budget_usd}"
        )
        return record

    def get_usage(self, user_id: str) -> dict:
        self._reset_global_day_if_needed()
        record = self._get_record(user_id)
        return {
            "user_id": user_id,
            "date": record.day,
            "requests": record.request_count,
            "input_tokens": record.input_tokens,
            "output_tokens": record.output_tokens,
            "cost_usd": record.total_cost_usd,
            "budget_usd": self.daily_budget_usd,
            "budget_remaining_usd": max(0, self.daily_budget_usd - record.total_cost_usd),
            "budget_used_pct": round(record.total_cost_usd / self.daily_budget_usd * 100, 1),
        }


# Singleton
cost_guard = CostGuard(daily_budget_usd=1.0, global_daily_budget_usd=10.0)

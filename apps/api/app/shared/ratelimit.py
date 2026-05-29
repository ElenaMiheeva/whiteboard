"""Простой token-bucket rate limiter поверх Redis (atomic INCR + EXPIRE)."""

from __future__ import annotations

from fastapi import Request

from app.shared.errors import RateLimited
from app.shared.redis import get_redis


async def check_rate_limit(*, key: str, limit: int, window_sec: int) -> None:
    """Бросает RateLimited, если за окно сделано больше `limit` обращений."""
    redis = get_redis()
    full_key = f"rl:{key}"
    pipe = redis.pipeline()
    pipe.incr(full_key, 1)
    pipe.expire(full_key, window_sec)
    count, _ = await pipe.execute()
    if int(count) > limit:
        raise RateLimited(details={"limit": limit, "window_sec": window_sec})


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"

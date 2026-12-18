"""Anti-extraction: the daily budget of full cell views, the captcha step and the bot pattern.

Spec §3: at most 300 full cell views a day per user; then a captcha, then 429; a client that walks
the cells in order is locked and reviewed. The counters live in Valkey (an in-memory stand-in in
tests and standalone runs) so they are shared by every replica.
"""

import json
import random
import time
from itertools import pairwise
from typing import Any, Protocol

from fastapi import Request
from redis.asyncio import Redis

from shafaf_api.errors import Problem
from shafaf_common.persian import to_persian_digits
from shafaf_common.signing import InvalidTokenError, sign, unsign

DAY = 86400
RECENT = 12  # cells remembered per user for the pattern check
LOCK_SECONDS = 3600
SEQUENTIAL_MIN = 10


class KeyValue(Protocol):
    async def incr(self, key: str, ttl: int) -> int: ...
    async def push(self, key: str, value: str, keep: int, ttl: int) -> list[str]: ...
    async def put(self, key: str, value: str, ttl: int) -> None: ...
    async def get(self, key: str) -> str | None: ...


class MemoryKV:
    def __init__(self) -> None:
        self._data: dict[str, tuple[float, Any]] = {}

    def _live(self, key: str) -> Any:
        item = self._data.get(key)
        if item and item[0] > time.time():
            return item[1]
        self._data.pop(key, None)
        return None

    async def incr(self, key: str, ttl: int) -> int:
        value = (self._live(key) or 0) + 1
        self._data[key] = (time.time() + ttl, value)
        return int(value)

    async def push(self, key: str, value: str, keep: int, ttl: int) -> list[str]:
        items = [*(self._live(key) or []), value][-keep:]
        self._data[key] = (time.time() + ttl, items)
        return items

    async def put(self, key: str, value: str, ttl: int) -> None:
        self._data[key] = (time.time() + ttl, value)

    async def get(self, key: str) -> str | None:
        value = self._live(key)
        return None if value is None else str(value)


class RedisKV:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def incr(self, key: str, ttl: int) -> int:
        value = int(await self._redis.incr(key))
        if value == 1:
            await self._redis.expire(key, ttl)
        return value

    async def push(self, key: str, value: str, keep: int, ttl: int) -> list[str]:
        await self._redis.rpush(key, value)
        await self._redis.ltrim(key, -keep, -1)
        await self._redis.expire(key, ttl)
        return [
            v.decode() if isinstance(v, bytes) else v for v in await self._redis.lrange(key, 0, -1)
        ]

    async def put(self, key: str, value: str, ttl: int) -> None:
        await self._redis.set(key, value, ex=ttl)

    async def get(self, key: str) -> str | None:
        raw = await self._redis.get(key)
        return None if raw is None else (raw.decode() if isinstance(raw, bytes) else str(raw))


def looks_sequential(keys: list[str]) -> bool:
    """A walk through the grid in sorted order: almost every step goes to a larger, new cell key."""
    if len(keys) < SEQUENTIAL_MIN:
        return False
    steps = list(pairwise(keys))
    ascending = sum(1 for a, b in steps if b > a)
    descending = sum(1 for a, b in steps if b < a)
    return max(ascending, descending) >= 0.9 * len(steps) and len(set(keys)) == len(keys)


def make_challenge(secret: bytes) -> dict[str, str]:
    a, b = random.SystemRandom().randint(10, 49), random.SystemRandom().randint(10, 49)
    return {
        "question": f"{to_persian_digits(str(a))} + {to_persian_digits(str(b))} = ؟",
        "token": sign(secret, "captcha", {"answer": a + b}, 300),
    }


def solve_challenge(secret: bytes, token: str, answer: int) -> str:
    try:
        body = unsign(secret, "captcha", token)
    except InvalidTokenError as exc:
        raise Problem(422, "verification-failed", "The challenge expired") from exc
    if body["answer"] != answer:
        raise Problem(422, "verification-failed", "Wrong answer")
    return sign(secret, "captcha-pass", {}, 3600)


class ViewGuard:
    def __init__(self, store: KeyValue, secret: bytes, daily_limit: int) -> None:
        self._store, self._secret, self._limit = store, secret, daily_limit

    async def charge(
        self, request: Request, access_hash: str, cell_key: str, *, cells: int = 1
    ) -> int:
        """Count full cell views; returns the views left today. Raises the spec's escalation."""
        locked = await self._store.get(f"lock:{access_hash}")
        if locked:
            raise Problem(
                429, "daily-quota-exceeded", "Locked for review", retry_after=LOCK_SECONDS
            )
        recent = await self._store.push(f"recent:{access_hash}", cell_key, RECENT, LOCK_SECONDS)
        if looks_sequential(recent):
            await self._store.put(f"lock:{access_hash}", "bot-pattern", LOCK_SECONDS)
            raise Problem(
                429,
                "daily-quota-exceeded",
                "Locked for review",
                retry_after=LOCK_SECONDS,
                review=True,
            )
        count = 0
        for _ in range(cells):
            count = await self._store.incr(
                f"views:{access_hash}:{int(time.time()) // DAY}", DAY + 60
            )
        if count <= self._limit:
            return self._limit - count
        passed = request.headers.get("x-shafaf-captcha")
        if count <= self._limit + 30 and passed:
            try:
                unsign(self._secret, "captcha-pass", passed)
            except InvalidTokenError:
                pass
            else:
                return 0
        if count <= self._limit + 30:
            raise Problem(
                429,
                "captcha-required",
                "Solve the challenge to continue",
                retry_after=60,
                challenge_url="/v1/captcha",
            )
        raise Problem(
            429,
            "daily-quota-exceeded",
            "The daily quota of cell views is used up",
            retry_after=DAY // 2,
        )

    async def remaining(self, access_hash: str) -> int:
        used = await self._store.get(f"views:{access_hash}:{int(time.time()) // DAY}")
        return max(0, self._limit - int(used or 0))


__all__ = ["KeyValue", "MemoryKV", "RedisKV", "ViewGuard", "json"]

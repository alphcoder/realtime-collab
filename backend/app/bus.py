"""Redis pub/sub fan-out so multiple server workers stay in sync.

Each board maps to a Redis channel ``board:{id}:events``. When a worker mutates a
board it publishes the event; every worker subscribed to that channel rebroadcasts
to its locally-connected WebSocket clients. This is what lets the platform scale
horizontally beyond a single process.

If Redis is not configured the bus degrades to a no-op and broadcasting happens
purely through the in-process :class:`ConnectionManager` — fine for a single
worker in local dev.
"""
from __future__ import annotations

import asyncio
import contextlib
from typing import Awaitable, Callable

EventHandler = Callable[[str, str], Awaitable[None]]


class EventBus:
    def __init__(self, redis):
        self._redis = redis
        self._task: asyncio.Task | None = None
        self._handler: EventHandler | None = None
        self._channels: set[str] = set()
        self._pubsub = None

    @staticmethod
    def _channel(board_id: str) -> str:
        return f"board:{board_id}:events"

    async def start(self, handler: EventHandler) -> None:
        """Begin listening; ``handler(board_id, raw_json)`` runs per message."""
        self._handler = handler
        if self._redis is None:
            return
        self._pubsub = self._redis.pubsub()
        self._task = asyncio.create_task(self._reader())

    async def subscribe(self, board_id: str) -> None:
        if self._redis is None or self._pubsub is None:
            return
        channel = self._channel(board_id)
        if channel not in self._channels:
            self._channels.add(channel)
            await self._pubsub.subscribe(channel)

    async def publish(self, board_id: str, raw: str) -> None:
        if self._redis is None:
            # No Redis: deliver straight to local subscribers.
            if self._handler is not None:
                await self._handler(board_id, raw)
            return
        await self._redis.publish(self._channel(board_id), raw)

    async def _reader(self) -> None:
        assert self._pubsub is not None
        async for message in self._pubsub.listen():
            if message is None or message.get("type") != "message":
                continue
            channel = message["channel"]
            if isinstance(channel, bytes):
                channel = channel.decode()
            board_id = channel.split(":")[1]
            data = message["data"]
            if isinstance(data, bytes):
                data = data.decode()
            if self._handler is not None:
                await self._handler(board_id, data)

    async def close(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        if self._pubsub is not None:
            with contextlib.suppress(Exception):
                await self._pubsub.aclose()

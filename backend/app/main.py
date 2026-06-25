"""CollabBoard — real-time collaborative kanban backend.

FastAPI app wiring together the Redis-backed store, the pub/sub event bus and the
WebSocket connection manager. The bus handler rebroadcasts events that arrive
from *other* workers to local clients, which is what makes the platform
horizontally scalable.
"""
from __future__ import annotations

import contextlib

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .bus import EventBus
from .config import get_settings
from .manager import ConnectionManager
from .store import BoardStore

settings = get_settings()


async def _make_redis():
    """Return an async Redis client, or ``None`` if unreachable."""
    try:
        import redis.asyncio as aioredis

        client = aioredis.from_url(settings.redis_url, decode_responses=True)
        await client.ping()
        return client
    except Exception:
        return None


def create_app() -> FastAPI:
    app = FastAPI(title="CollabBoard", version="1.0.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    manager = ConnectionManager()

    @app.on_event("startup")
    async def _startup() -> None:
        redis = await _make_redis()
        app.state.redis = redis
        app.state.store = BoardStore(redis)
        app.state.manager = manager
        app.state.bus = EventBus(redis)

        async def _on_bus_event(board_id: str, raw: str) -> None:
            # An event arrived from another worker (or the local no-redis path);
            # fan it out to this worker's connected clients.
            await manager.broadcast_local(board_id, raw)

        await app.state.bus.start(_on_bus_event)

    @app.on_event("shutdown")
    async def _shutdown() -> None:
        with contextlib.suppress(Exception):
            await app.state.bus.close()
        if app.state.redis is not None:
            with contextlib.suppress(Exception):
                await app.state.redis.aclose()

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "redis": app.state.redis is not None}

    from .routers import boards, ws

    app.include_router(boards.router)
    app.include_router(ws.router)
    return app


app = create_app()

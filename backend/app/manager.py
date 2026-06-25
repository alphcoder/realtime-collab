"""In-process WebSocket connection registry and presence tracking."""
from __future__ import annotations

import time

from fastapi import WebSocket

from .models import Presence


class ConnectionManager:
    """Tracks live WebSocket connections and presence, grouped by board."""

    def __init__(self) -> None:
        # board_id -> {client_id: WebSocket}
        self._rooms: dict[str, dict[str, WebSocket]] = {}
        # board_id -> {client_id: Presence}
        self._presence: dict[str, dict[str, Presence]] = {}

    async def connect(self, board_id: str, client_id: str, ws: WebSocket,
                      name: str, color: str) -> None:
        await ws.accept()
        self._rooms.setdefault(board_id, {})[client_id] = ws
        self._presence.setdefault(board_id, {})[client_id] = Presence(
            client_id=client_id, name=name, color=color,
        )

    def disconnect(self, board_id: str, client_id: str) -> None:
        self._rooms.get(board_id, {}).pop(client_id, None)
        self._presence.get(board_id, {}).pop(client_id, None)
        if not self._rooms.get(board_id):
            self._rooms.pop(board_id, None)
            self._presence.pop(board_id, None)

    def touch(self, board_id: str, client_id: str,
              cursor_x: float | None = None,
              cursor_y: float | None = None) -> None:
        p = self._presence.get(board_id, {}).get(client_id)
        if p is None:
            return
        p.last_seen = time.time()
        if cursor_x is not None:
            p.cursor_x = cursor_x
        if cursor_y is not None:
            p.cursor_y = cursor_y

    def roster(self, board_id: str) -> list[Presence]:
        return list(self._presence.get(board_id, {}).values())

    async def broadcast_local(self, board_id: str, raw: str,
                              skip: str | None = None) -> None:
        """Send a raw JSON frame to every local client on the board."""
        dead: list[str] = []
        for client_id, ws in self._rooms.get(board_id, {}).items():
            if client_id == skip:
                continue
            try:
                await ws.send_text(raw)
            except Exception:
                dead.append(client_id)
        for client_id in dead:
            self.disconnect(board_id, client_id)

    def has_local_clients(self, board_id: str) -> bool:
        return bool(self._rooms.get(board_id))

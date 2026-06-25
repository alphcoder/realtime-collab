"""Pydantic models for boards, columns, cards and realtime events."""
from __future__ import annotations

import time
import uuid
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


def _id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> float:
    return time.time()


class Card(BaseModel):
    id: str = Field(default_factory=_id)
    column_id: str
    title: str
    description: str = ""
    # Fractional rank lets us insert between two cards without renumbering.
    rank: float = 0.0
    updated_at: float = Field(default_factory=_now)


class Column(BaseModel):
    id: str = Field(default_factory=_id)
    title: str
    rank: float = 0.0


class Board(BaseModel):
    id: str = Field(default_factory=_id)
    name: str = "Untitled board"
    columns: list[Column] = Field(default_factory=list)
    cards: list[Card] = Field(default_factory=list)
    # Monotonic version, bumped on every mutation for conflict detection.
    version: int = 0


class Presence(BaseModel):
    client_id: str
    name: str
    color: str
    cursor_x: float | None = None
    cursor_y: float | None = None
    last_seen: float = Field(default_factory=_now)


# ── Realtime events ──────────────────────────────────────────────
class EventType(str, Enum):
    sync = "sync"               # full board snapshot (server → client)
    card_create = "card_create"
    card_update = "card_update"
    card_move = "card_move"
    card_delete = "card_delete"
    column_create = "column_create"
    cursor = "cursor"           # ephemeral cursor position
    presence = "presence"       # presence roster (server → client)
    ping = "ping"


class Event(BaseModel):
    type: EventType
    # Identifies the originating client so we can skip echoing to sender.
    client_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)

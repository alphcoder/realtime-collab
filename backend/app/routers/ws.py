"""WebSocket endpoint driving the real-time collaboration loop.

Protocol (JSON frames):

  client → server
    {type: "card_create",  payload: {column_id, title, description}}
    {type: "card_update",  payload: {id, title?, description?}}
    {type: "card_move",    payload: {id, column_id, rank}}
    {type: "card_delete",  payload: {id}}
    {type: "column_create",payload: {title}}
    {type: "cursor",       payload: {x, y}}          # ephemeral
    {type: "ping"}

  server → client
    {type: "sync",     payload: <Board>}             # on connect
    {type: "presence", payload: {users: [...]}}      # roster changes
    {type: "card_*"/"column_*"/"cursor", ...}        # rebroadcast mutations

Mutations are persisted via the store, then published to the Redis bus so every
worker (and through it every client) receives them. Cursor and presence frames
are ephemeral and skip persistence.
"""
from __future__ import annotations

import json
import secrets

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..models import Event, EventType

router = APIRouter()

# Distinct colors handed out to collaborators for cursors/avatars.
_PALETTE = [
    "#b15f2c", "#2c7fb1", "#2cb17f", "#8b5cf6",
    "#e05a7d", "#d99a2c", "#3aa3a3", "#c44dff",
]


def _pick_color(seed: str) -> str:
    return _PALETTE[hash(seed) % len(_PALETTE)]


async def _presence_frame(manager, board_id: str) -> str:
    roster = [p.model_dump() for p in manager.roster(board_id)]
    return Event(type=EventType.presence, payload={"users": roster}).model_dump_json()


@router.websocket("/ws/{board_id}")
async def board_ws(ws: WebSocket, board_id: str):
    app = ws.app
    store = app.state.store
    manager = app.state.manager
    bus = app.state.bus

    client_id = secrets.token_hex(6)
    name = ws.query_params.get("name") or f"Guest-{client_id[:4]}"
    color = _pick_color(client_id)

    await manager.connect(board_id, client_id, ws, name, color)
    await bus.subscribe(board_id)

    # 1) Send the joining client the current board snapshot + their identity.
    board = await store.get_or_create(board_id)
    await ws.send_text(Event(
        type=EventType.sync,
        payload={"board": board.model_dump(),
                 "you": {"client_id": client_id, "name": name, "color": color}},
    ).model_dump_json())

    # 2) Announce the updated roster to everyone.
    await manager.broadcast_local(board_id, await _presence_frame(manager, board_id))

    try:
        while True:
            raw = await ws.receive_text()
            try:
                event = Event.model_validate_json(raw)
            except Exception:
                continue
            event.client_id = client_id
            await _handle(event, board_id, client_id, store, manager, bus)
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(board_id, client_id)
        if manager.has_local_clients(board_id):
            await manager.broadcast_local(
                board_id, await _presence_frame(manager, board_id))


async def _handle(event: Event, board_id: str, client_id: str,
                  store, manager, bus) -> None:
    t = event.type
    p = event.payload

    if t == EventType.ping:
        manager.touch(board_id, client_id)
        return

    if t == EventType.cursor:
        # Ephemeral: update presence, rebroadcast cursor to others only.
        manager.touch(board_id, client_id,
                      cursor_x=p.get("x"), cursor_y=p.get("y"))
        frame = Event(type=EventType.cursor, client_id=client_id,
                      payload={"client_id": client_id, "x": p.get("x"),
                               "y": p.get("y")}).model_dump_json()
        await manager.broadcast_local(board_id, frame, skip=client_id)
        return

    # ── persisted mutations ──────────────────────────────────────
    out: Event | None = None
    if t == EventType.card_create:
        _, card = await store.add_card(
            board_id, p["column_id"], p.get("title", "Untitled"),
            p.get("description", ""))
        out = Event(type=t, client_id=client_id, payload={"card": card.model_dump()})
    elif t == EventType.card_update:
        _, card = await store.update_card(
            board_id, p["id"], title=p.get("title"),
            description=p.get("description"))
        if card:
            out = Event(type=t, client_id=client_id,
                        payload={"card": card.model_dump()})
    elif t == EventType.card_move:
        _, card = await store.update_card(
            board_id, p["id"], column_id=p.get("column_id"), rank=p.get("rank"))
        if card:
            out = Event(type=t, client_id=client_id,
                        payload={"card": card.model_dump()})
    elif t == EventType.card_delete:
        await store.delete_card(board_id, p["id"])
        out = Event(type=t, client_id=client_id, payload={"id": p["id"]})
    elif t == EventType.column_create:
        _, column = await store.add_column(board_id, p.get("title", "New column"))
        out = Event(type=t, client_id=client_id,
                    payload={"column": column.model_dump()})

    if out is not None:
        # Publish to the bus → every worker rebroadcasts to its clients.
        await bus.publish(board_id, out.model_dump_json())

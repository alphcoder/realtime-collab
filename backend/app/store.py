"""Board persistence backed by Redis with an in-memory fallback.

The full board state is stored as a single JSON blob per board under the key
``board:{id}``. Mutations are applied through :class:`BoardStore` so the version
counter stays authoritative. Redis is optional for local development — if it is
unavailable the store keeps everything in process memory.
"""
from __future__ import annotations

import json

from .models import Board, Card, Column


class BoardStore:
    def __init__(self, redis):
        self._redis = redis
        self._mem: dict[str, Board] = {}

    @staticmethod
    def _key(board_id: str) -> str:
        return f"board:{board_id}"

    async def get(self, board_id: str) -> Board | None:
        if self._redis is not None:
            raw = await self._redis.get(self._key(board_id))
            if raw is None:
                return None
            return Board.model_validate_json(raw)
        return self._mem.get(board_id)

    async def save(self, board: Board) -> None:
        if self._redis is not None:
            await self._redis.set(self._key(board.id), board.model_dump_json())
        else:
            self._mem[board.id] = board

    async def create(self, name: str) -> Board:
        board = Board(name=name)
        # Seed a board with the three classic kanban columns.
        for i, title in enumerate(("To Do", "In Progress", "Done")):
            board.columns.append(Column(title=title, rank=float(i)))
        await self.save(board)
        return board

    async def get_or_create(self, board_id: str) -> Board:
        board = await self.get(board_id)
        if board is None:
            board = Board(id=board_id, name="Demo board")
            for i, title in enumerate(("To Do", "In Progress", "Done")):
                board.columns.append(Column(title=title, rank=float(i)))
            await self.save(board)
        return board

    # ── mutations ────────────────────────────────────────────────
    async def add_card(self, board_id: str, column_id: str, title: str,
                       description: str = "") -> tuple[Board, Card]:
        board = await self.get_or_create(board_id)
        siblings = [c for c in board.cards if c.column_id == column_id]
        rank = max((c.rank for c in siblings), default=0.0) + 1.0
        card = Card(column_id=column_id, title=title,
                    description=description, rank=rank)
        board.cards.append(card)
        board.version += 1
        await self.save(board)
        return board, card

    async def update_card(self, board_id: str, card_id: str,
                          **changes) -> tuple[Board, Card | None]:
        board = await self.get_or_create(board_id)
        card = next((c for c in board.cards if c.id == card_id), None)
        if card is None:
            return board, None
        for field in ("title", "description", "column_id", "rank"):
            if field in changes and changes[field] is not None:
                setattr(card, field, changes[field])
        board.version += 1
        await self.save(board)
        return board, card

    async def delete_card(self, board_id: str, card_id: str) -> Board:
        board = await self.get_or_create(board_id)
        board.cards = [c for c in board.cards if c.id != card_id]
        board.version += 1
        await self.save(board)
        return board

    async def add_column(self, board_id: str, title: str) -> tuple[Board, Column]:
        board = await self.get_or_create(board_id)
        rank = max((c.rank for c in board.columns), default=0.0) + 1.0
        column = Column(title=title, rank=rank)
        board.columns.append(column)
        board.version += 1
        await self.save(board)
        return board, column

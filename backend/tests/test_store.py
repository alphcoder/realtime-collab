"""Store mutation tests using the in-memory fallback (no Redis required)."""
import pytest

from app.store import BoardStore

pytestmark = pytest.mark.asyncio


async def _store() -> BoardStore:
    return BoardStore(redis=None)


async def test_create_seeds_three_columns():
    store = await _store()
    board = await store.create("My board")
    assert board.name == "My board"
    assert [c.title for c in board.columns] == ["To Do", "In Progress", "Done"]
    assert board.version == 0


async def test_add_card_bumps_version_and_ranks():
    store = await _store()
    board = await store.create("b")
    col = board.columns[0].id

    board, c1 = await store.add_card(board.id, col, "first")
    board, c2 = await store.add_card(board.id, col, "second")

    assert board.version == 2
    assert c2.rank > c1.rank
    assert len(board.cards) == 2


async def test_move_card_between_columns():
    store = await _store()
    board = await store.create("b")
    src, dst = board.columns[0].id, board.columns[1].id
    board, card = await store.add_card(board.id, src, "task")

    board, moved = await store.update_card(
        board.id, card.id, column_id=dst, rank=5.0)

    assert moved.column_id == dst
    assert moved.rank == 5.0


async def test_delete_card():
    store = await _store()
    board = await store.create("b")
    col = board.columns[0].id
    board, card = await store.add_card(board.id, col, "task")

    board = await store.delete_card(board.id, card.id)
    assert board.cards == []


async def test_get_or_create_is_idempotent():
    store = await _store()
    a = await store.get_or_create("fixed-id")
    b = await store.get_or_create("fixed-id")
    assert a.id == b.id == "fixed-id"

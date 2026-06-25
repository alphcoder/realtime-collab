"""REST endpoints for creating boards and fetching snapshots."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ..models import Board

router = APIRouter(prefix="/api/boards", tags=["boards"])


class CreateBoardRequest(BaseModel):
    name: str = "Untitled board"


@router.post("", response_model=Board)
async def create_board(body: CreateBoardRequest, request: Request) -> Board:
    store = request.app.state.store
    return await store.create(body.name)


@router.get("/{board_id}", response_model=Board)
async def get_board(board_id: str, request: Request) -> Board:
    store = request.app.state.store
    board = await store.get(board_id)
    if board is None:
        raise HTTPException(status_code=404, detail="Board not found")
    return board

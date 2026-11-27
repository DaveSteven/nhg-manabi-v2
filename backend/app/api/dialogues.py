"""情景会话 (ADR-0033): signed-in, read-only list and detail.

Visible = `published` AND (public OR owned by the caller). Provenance columns
(source, model, prompt version, hash, owner, status) are never returned.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text

from app.auth import get_current_user_id
from app.db.engine import get_engine

router = APIRouter()

_COLUMNS = ("id, category, level, title_ja, title_zh, keywords")
_VISIBLE = ("status = 'published'"
            " AND (owner_user_id IS NULL OR owner_user_id = :u)")


@router.get("/api/dialogues")
def list_dialogues(user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    with get_engine().connect() as conn:
        rows = conn.execute(text(
            f"SELECT {_COLUMNS}, body -> 'scene' AS scene FROM dialogues"
            f" WHERE {_VISIBLE} ORDER BY category, id"),
            {"u": user_id}).mappings().all()
    return {"dialogues": [dict(r) for r in rows]}


@router.get("/api/dialogues/{dialogue_id}")
def get_dialogue(dialogue_id: str,
                 user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    with get_engine().connect() as conn:
        row = conn.execute(text(
            f"SELECT {_COLUMNS}, body FROM dialogues"
            f" WHERE id = :id AND {_VISIBLE}"),
            {"id": dialogue_id, "u": user_id}).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail={
            "code": "dialogue_not_found", "message": "no such dialogue"})
    head = {k: v for k, v in row.items() if k != "body"}
    return {**head, **row["body"]}

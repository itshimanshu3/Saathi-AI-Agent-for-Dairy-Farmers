"""Short-term memory (recent messages, pending states) and long-term memory (animal notes)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Animal, ConversationState, Message

STATE_TTL = {"confirm": timedelta(hours=2), "triage": timedelta(hours=24)}


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def recent_messages(db: Session, farmer_id: int, limit: int = 10) -> list[Message]:
    rows = db.scalars(
        select(Message).where(Message.farmer_id == farmer_id, Message.channel != "digest_internal")
        .order_by(Message.created_at.desc(), Message.id.desc()).limit(limit)
    ).all()
    return list(reversed(rows))


def add_message(db: Session, farmer_id: int, role: str, content: str, channel: str = "web", meta: dict | None = None) -> Message:
    m = Message(farmer_id=farmer_id, role=role, content=content, channel=channel, meta=meta or {})
    db.add(m)
    db.flush()
    return m


def get_state(db: Session, farmer_id: int, kind: str) -> ConversationState | None:
    st = db.scalar(select(ConversationState).where(ConversationState.farmer_id == farmer_id, ConversationState.kind == kind))
    if st and _aware(st.expires_at) < datetime.now(UTC):
        db.delete(st)
        db.flush()
        return None
    return st


def set_state(db: Session, farmer_id: int, kind: str, payload: dict) -> ConversationState:
    clear_state(db, farmer_id, kind)
    st = ConversationState(farmer_id=farmer_id, kind=kind, payload=payload,
                           expires_at=datetime.now(UTC) + STATE_TTL[kind])
    db.add(st)
    db.flush()
    return st


def clear_state(db: Session, farmer_id: int, kind: str) -> None:
    db.execute(delete(ConversationState).where(ConversationState.farmer_id == farmer_id, ConversationState.kind == kind))
    db.flush()


def latest_state(db: Session, farmer_id: int) -> ConversationState | None:
    states = [s for s in (get_state(db, farmer_id, "confirm"), get_state(db, farmer_id, "triage")) if s]
    return max(states, key=lambda s: _aware(s.created_at)) if states else None


def add_animal_note(db: Session, animal: Animal, note: str, when: str) -> None:
    line = f"[{when}] {note.strip()}"
    animal.notes = f"{animal.notes}\n{line}" if animal.notes else line
    db.flush()

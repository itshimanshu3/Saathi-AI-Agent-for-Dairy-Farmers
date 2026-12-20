"""SQLAlchemy ORM models.

Every farmer-owned row carries ``farmer_id`` (directly or through ``animal_id``) so that
all queries can be scoped to the logged-in farmer.
"""

from __future__ import annotations

import datetime as dt
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """Timestamp stored as UTC and always read back timezone-aware.

    SQLite keeps no offset, so a plain ``DateTime(timezone=True)`` comes back naive and the API would send
    ``2026-12-08T20:50:10`` - which a browser in India reads as local time, 5h30 off. This type attaches
    UTC on the way out (and normalises to UTC on the way in), so ``isoformat()`` always carries ``+00:00``.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Farmer(Base):
    __tablename__ = "farmers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(15), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    village: Mapped[str | None] = mapped_column(String(120))
    district: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[str] = mapped_column(String(80), default="Madhya Pradesh")
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    language: Mapped[str] = mapped_column(String(12), default="en")  # en | hi
    # milk pricing: "fat_snf" (two-axis) or "flat"
    milk_price_mode: Mapped[str] = mapped_column(String(12), default="fat_snf")
    price_per_kg_fat: Mapped[float] = mapped_column(Float, default=400.0)
    price_per_kg_snf: Mapped[float] = mapped_column(Float, default=250.0)
    flat_price_per_litre: Mapped[float] = mapped_column(Float, default=40.0)
    weather_scenario: Mapped[str] = mapped_column(String(20), default="seasonal")  # mock only
    telegram_chat_id: Mapped[str | None] = mapped_column(String(40), unique=True)
    telegram_link_code: Mapped[str | None] = mapped_column(String(12))
    # WhatsApp: the sender id (country code + number) saved on the farmer's first message, and the time of
    # their latest message (WhatsApp only allows free-form messages within 24 hours of it).
    whatsapp_id: Mapped[str | None] = mapped_column(String(20), unique=True)
    whatsapp_last_inbound_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    animals: Mapped[list[Animal]] = relationship(back_populates="farmer", cascade="all, delete-orphan")


class Animal(Base):
    __tablename__ = "animals"
    __table_args__ = (
        UniqueConstraint("farmer_id", "name", name="uq_animal_farmer_name"),
        CheckConstraint("species in ('cow','buffalo')", name="ck_animal_species"),
        CheckConstraint("sex in ('F','M')", name="ck_animal_sex"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), index=True)
    tag_id: Mapped[str] = mapped_column(String(12), unique=True, index=True)  # Bharat Pashudhan 12-digit
    name: Mapped[str] = mapped_column(String(60))
    name_hi: Mapped[str | None] = mapped_column(String(60))  # Devanagari spelling
    species: Mapped[str] = mapped_column(String(10), default="cow")
    breed: Mapped[str] = mapped_column(String(60), default="Crossbred")
    sex: Mapped[str] = mapped_column(String(1), default="F")
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    lactation_number: Mapped[int] = mapped_column(Integer, default=0)
    last_calving_date: Mapped[date | None] = mapped_column(Date)
    # milking | dry | heifer | calf | sold | dead
    status: Mapped[str] = mapped_column(String(12), default="milking")
    weight_kg: Mapped[float] = mapped_column(Float, default=350.0)
    is_pregnant: Mapped[bool] = mapped_column(Boolean, default=False)
    last_heat_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)  # long-term memory about the animal
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    farmer: Mapped[Farmer] = relationship(back_populates="animals")
    milk_records: Mapped[list[MilkRecord]] = relationship(back_populates="animal", cascade="all, delete-orphan")
    vaccinations: Mapped[list[Vaccination]] = relationship(back_populates="animal", cascade="all, delete-orphan")
    inseminations: Mapped[list[Insemination]] = relationship(back_populates="animal", cascade="all, delete-orphan")
    treatments: Mapped[list[Treatment]] = relationship(back_populates="animal", cascade="all, delete-orphan")


class MilkRecord(Base):
    __tablename__ = "milk_records"
    __table_args__ = (
        UniqueConstraint("animal_id", "date", "session", name="uq_milk_animal_day_session"),
        CheckConstraint("litres >= 0 AND litres <= 60", name="ck_milk_litres"),
        CheckConstraint("session in ('morning','evening')", name="ck_milk_session"),
        Index("ix_milk_animal_date", "animal_id", "date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date, index=True)
    session: Mapped[str] = mapped_column(String(8), default="morning")
    litres: Mapped[float] = mapped_column(Float)
    fat_pct: Mapped[float | None] = mapped_column(Float)
    snf_pct: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(16), default="web")  # web|chat|voice|telegram|seed
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    animal: Mapped[Animal] = relationship(back_populates="milk_records")


class Vaccination(Base):
    """Vaccinations and dewormings given (kind = vaccine | deworming)."""

    __tablename__ = "vaccinations"

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"), index=True)
    vaccine_code: Mapped[str] = mapped_column(String(20))  # FMD, HS, BQ, LSD, BRU, DEWORM...
    kind: Mapped[str] = mapped_column(String(12), default="vaccine")
    date_given: Mapped[date] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16), default="web")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    animal: Mapped[Animal] = relationship(back_populates="vaccinations")


class Insemination(Base):
    __tablename__ = "inseminations"

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date)
    method: Mapped[str] = mapped_column(String(10), default="AI")  # AI | natural
    bull_or_semen: Mapped[str | None] = mapped_column(String(80))
    technician: Mapped[str | None] = mapped_column(String(80))
    # pending | positive | negative
    pregnancy_result: Mapped[str] = mapped_column(String(10), default="pending")
    pregnancy_checked_on: Mapped[dt.date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(16), default="web")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    animal: Mapped[Animal] = relationship(back_populates="inseminations")


class Treatment(Base):
    """A treatment given by a vet / para-vet, recorded by the farmer (the agent never prescribes)."""

    __tablename__ = "treatments"

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date)
    condition: Mapped[str] = mapped_column(String(120))
    treated_by: Mapped[str | None] = mapped_column(String(80))
    notes: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16), default="web")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    animal: Mapped[Animal] = relationship(back_populates="treatments")


class HealthCase(Base):
    """Result of a triage conversation."""

    __tablename__ = "health_cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), index=True)
    animal_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id", ondelete="SET NULL"), index=True)
    symptoms: Mapped[list] = mapped_column(JSON, default=list)
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    urgency: Mapped[str] = mapped_column(String(12))  # emergency | vet_24h | monitor
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    advice: Mapped[str] = mapped_column(Text, default="")
    escalated_1962: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open | resolved
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class FeedPrice(Base):
    __tablename__ = "feed_prices"
    __table_args__ = (UniqueConstraint("farmer_id", "feed_code", name="uq_feed_price"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), index=True)
    feed_code: Mapped[str] = mapped_column(String(30))
    price_per_kg: Mapped[float] = mapped_column(Float)
    available: Mapped[bool] = mapped_column(Boolean, default=True)


class RationPlan(Base):
    __tablename__ = "ration_plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), index=True)
    animal_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"), index=True)
    inputs: Mapped[dict] = mapped_column(JSON)
    plan: Mapped[dict] = mapped_column(JSON)
    daily_cost: Mapped[float] = mapped_column(Float)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class Reminder(Base):
    __tablename__ = "reminders"
    __table_args__ = (UniqueConstraint("farmer_id", "dedupe_key", name="uq_reminder_dedupe"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), index=True)
    animal_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"), index=True)
    # vaccination | deworming | heat | pregnancy_check | dry_off | calving | follow_up | custom
    kind: Mapped[str] = mapped_column(String(20))
    due_date: Mapped[date] = mapped_column(Date, index=True)
    title: Mapped[str] = mapped_column(String(200))
    detail: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending | done | dismissed
    created_by: Mapped[str] = mapped_column(String(12), default="system")  # system | agent | farmer
    dedupe_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (UniqueConstraint("farmer_id", "dedupe_key", name="uq_alert_dedupe"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), index=True)
    animal_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # yield_drop | heat_stress | health | missing_records
    severity: Mapped[str] = mapped_column(String(10), default="medium")  # low | medium | high
    message: Mapped[str] = mapped_column(Text)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    dedupe_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)


class Message(Base):
    """Conversation history (short-term memory) for every channel."""

    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_farmer_created", "farmer_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"))
    channel: Mapped[str] = mapped_column(String(12), default="web")  # web | telegram | whatsapp | digest
    role: Mapped[str] = mapped_column(String(10))  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class ConversationState(Base):
    """Pending human-in-the-loop state: a record awaiting confirmation or an open triage."""

    __tablename__ = "conversation_states"
    __table_args__ = (UniqueConstraint("farmer_id", "kind", name="uq_state_farmer_kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(12))  # confirm | triage
    payload: Mapped[dict] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class AgentRun(Base):
    """Execution log of one agent turn (user message or scheduled job)."""

    __tablename__ = "agent_runs"
    __table_args__ = (Index("ix_agent_runs_farmer_created", "farmer_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int | None] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"))
    trigger: Mapped[str] = mapped_column(String(12))  # user | scheduler
    channel: Mapped[str] = mapped_column(String(12), default="web")
    mode: Mapped[str] = mapped_column(String(12))  # offline | groq | offline_fallback
    input_text: Mapped[str] = mapped_column(Text, default="")
    route: Mapped[str] = mapped_column(String(30), default="")
    intent: Mapped[str | None] = mapped_column(String(40))
    steps: Mapped[list] = mapped_column(JSON, default=list)
    safety: Mapped[dict] = mapped_column(JSON, default=dict)
    output_text: Mapped[str] = mapped_column(Text, default="")
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

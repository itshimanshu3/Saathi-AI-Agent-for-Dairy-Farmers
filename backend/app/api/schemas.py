"""Request bodies with validation (all user input enters the system through these)."""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.timeutil import today

PHONE_RX = re.compile(r"^[6-9]\d{9}$")
CLEAN_RX = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean(text: str | None, limit: int) -> str | None:
    if text is None:
        return None
    t = CLEAN_RX.sub("", text).strip()
    return t[:limit] if t else None


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _not_future(v: date | None) -> date | None:
    if v is not None and v > today():
        raise ValueError("date cannot be in the future")
    return v


class RegisterIn(Strict):
    name: str = Field(min_length=2, max_length=120)
    phone: str
    password: str = Field(min_length=8, max_length=128)
    village: str | None = Field(None, max_length=120)
    district: str | None = Field(None, max_length=120)
    state: str = Field("Madhya Pradesh", max_length=80)
    language: Literal["en", "hi"] = "en"
    latitude: float | None = Field(None, ge=6, le=38)
    longitude: float | None = Field(None, ge=68, le=98)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        v = re.sub(r"[\s-]", "", v)
        v = v.removeprefix("+91")
        if not PHONE_RX.match(v):
            raise ValueError("enter a 10-digit Indian mobile number")
        return v

    @field_validator("name", "village", "district", "state")
    @classmethod
    def _clean(cls, v: str | None) -> str | None:
        return clean(v, 120)


class LoginIn(Strict):
    phone: str = Field(min_length=10, max_length=15)
    password: str = Field(min_length=1, max_length=128)


class AnimalIn(Strict):
    tag_id: str = Field(pattern=r"^\d{12}$", description="12-digit Bharat Pashudhan ear-tag number")
    name: str = Field(min_length=1, max_length=60)
    name_hi: str | None = Field(None, max_length=60)
    species: Literal["cow", "buffalo"] = "cow"
    breed: str = Field("Crossbred", max_length=60)
    sex: Literal["F", "M"] = "F"
    date_of_birth: date | None = None
    lactation_number: int = Field(0, ge=0, le=15)
    last_calving_date: date | None = None
    status: Literal["milking", "dry", "heifer", "calf", "sold", "dead"] = "milking"
    weight_kg: float = Field(350, ge=20, le=1200)
    is_pregnant: bool = False
    notes: str | None = Field(None, max_length=2000)

    _d1 = field_validator("date_of_birth", "last_calving_date")(lambda cls, v: _not_future(v))

    @field_validator("name", "name_hi", "breed", "notes")
    @classmethod
    def _clean(cls, v: str | None) -> str | None:
        return clean(v, 2000)


class AnimalPatch(Strict):
    name: str | None = Field(None, min_length=1, max_length=60)
    name_hi: str | None = Field(None, max_length=60)
    breed: str | None = Field(None, max_length=60)
    date_of_birth: date | None = None
    lactation_number: int | None = Field(None, ge=0, le=15)
    last_calving_date: date | None = None
    status: Literal["milking", "dry", "heifer", "calf", "sold", "dead"] | None = None
    weight_kg: float | None = Field(None, ge=20, le=1200)
    is_pregnant: bool | None = None
    notes: str | None = Field(None, max_length=2000)

    _d1 = field_validator("date_of_birth", "last_calving_date")(lambda cls, v: _not_future(v))


class MilkIn(Strict):
    date: date
    session: Literal["morning", "evening"]
    litres: float = Field(ge=0, le=60)
    fat_pct: float | None = Field(None, ge=1, le=15)
    snf_pct: float | None = Field(None, ge=5, le=12)

    _d = field_validator("date")(lambda cls, v: _not_future(v))


class EventIn(Strict):
    type: Literal["vaccination", "insemination", "heat", "calving", "pregnancy", "treatment"]
    date: date
    vaccine_code: Literal["FMD", "HS", "BQ", "LSD", "BRU", "DEWORM"] | None = None
    method: Literal["AI", "natural"] | None = None
    bull_or_semen: str | None = Field(None, max_length=80)
    positive: bool | None = None
    condition: str | None = Field(None, max_length=120)
    treated_by: str | None = Field(None, max_length=80)

    _d = field_validator("date")(lambda cls, v: _not_future(v))


class ChatIn(Strict):
    text: str = Field(min_length=1, max_length=1000)

    @field_validator("text")
    @classmethod
    def _clean(cls, v: str) -> str:
        v = clean(v, 1000) or ""
        if not v:
            raise ValueError("empty message")
        return v


class RationIn(Strict):
    animal_id: int | None = None
    weight_kg: float | None = Field(None, ge=50, le=1200)
    milk_litres: float | None = Field(None, ge=0, le=40)
    fat_pct: float | None = Field(None, ge=2, le=12)
    months_pregnant: float | None = Field(None, ge=0, le=10)
    save: bool = False


class ProfileIn(Strict):
    name: str | None = Field(None, min_length=2, max_length=120)
    village: str | None = Field(None, max_length=120)
    district: str | None = Field(None, max_length=120)
    language: Literal["en", "hi"] | None = None
    latitude: float | None = Field(None, ge=6, le=38)
    longitude: float | None = Field(None, ge=68, le=98)
    weather_scenario: Literal["seasonal", "heatwave"] | None = None


class PricingIn(Strict):
    milk_price_mode: Literal["fat_snf", "flat"]
    price_per_kg_fat: float = Field(ge=50, le=2000)
    price_per_kg_snf: float = Field(ge=20, le=2000)
    flat_price_per_litre: float = Field(ge=5, le=500)


class FeedPriceIn(Strict):
    feed_code: str = Field(pattern=r"^[a-z_]{2,30}$")
    price_per_kg: float = Field(ge=0, le=500)
    available: bool = True


class FeedPricesIn(Strict):
    items: list[FeedPriceIn] = Field(max_length=50)


class ReminderIn(Strict):
    animal_id: int | None = None
    due_date: date
    title: str = Field(min_length=2, max_length=200)
    detail: str | None = Field(None, max_length=1000)

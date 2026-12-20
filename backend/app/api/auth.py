"""Registration, login (bcrypt + JWT) and the current farmer's profile."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent import responses as R
from app.api.schemas import LoginIn, RegisterIn
from app.db import get_db
from app.deps import get_current_farmer
from app.models import Farmer
from app.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Simple in-process brute-force guard: 5 failed logins per phone+IP per 5 minutes.
WINDOW_S, MAX_FAILS = 300, 5
_fails: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()
_DUMMY_HASH = hash_password("timing-equaliser-not-a-password")


def _key(phone: str, request: Request) -> str:
    return f"{phone}|{request.client.host if request.client else '-'}"


def _blocked(key: str) -> bool:
    now = time.monotonic()
    with _lock:
        q = _fails[key]
        while q and now - q[0] > WINDOW_S:
            q.popleft()
        return len(q) >= MAX_FAILS


def _record_fail(key: str) -> None:
    with _lock:
        _fails[key].append(time.monotonic())


def reset_rate_limit() -> None:
    with _lock:
        _fails.clear()


def farmer_out(f: Farmer) -> dict:
    return {"id": f.id, "name": f.name, "phone": f.phone, "village": f.village, "district": f.district, "state": f.state,
            "language": R.norm(f.language), "latitude": f.latitude, "longitude": f.longitude, "milk_price_mode": f.milk_price_mode,
            "price_per_kg_fat": f.price_per_kg_fat, "price_per_kg_snf": f.price_per_kg_snf,
            "flat_price_per_litre": f.flat_price_per_litre, "weather_scenario": f.weather_scenario,
            "telegram_linked": bool(f.telegram_chat_id), "whatsapp_linked": bool(f.whatsapp_id)}


@router.post("/register", status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)) -> dict:
    if db.scalar(select(Farmer.id).where(Farmer.phone == body.phone)):
        raise HTTPException(status.HTTP_409_CONFLICT, "This phone number is already registered")
    f = Farmer(name=body.name, phone=body.phone, password_hash=hash_password(body.password), village=body.village,
               district=body.district, state=body.state, language=body.language, latitude=body.latitude, longitude=body.longitude)
    db.add(f)
    db.commit()
    return {"access_token": create_access_token(f.id), "token_type": "bearer", "farmer": farmer_out(f)}


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)) -> dict:
    phone = body.phone.replace(" ", "").removeprefix("+91")
    key = _key(phone, request)
    if _blocked(key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Try again in a few minutes.")
    f = db.scalar(select(Farmer).where(Farmer.phone == phone))
    ok = verify_password(body.password, f.password_hash if f else _DUMMY_HASH)
    if not f or not ok:
        _record_fail(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong phone number or password")
    return {"access_token": create_access_token(f.id), "token_type": "bearer", "farmer": farmer_out(f)}


@router.get("/me")
def me(farmer: Farmer = Depends(get_current_farmer)) -> dict:
    return farmer_out(farmer)

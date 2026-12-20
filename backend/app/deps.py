"""FastAPI dependencies: DB session and the authenticated farmer."""

from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Animal, Farmer
from app.security import decode_access_token

bearer = HTTPBearer(auto_error=False)


def get_current_farmer(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> Farmer:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated", {"WWW-Authenticate": "Bearer"})
    farmer_id = decode_access_token(creds.credentials)
    farmer = db.get(Farmer, farmer_id) if farmer_id else None
    if farmer is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token", {"WWW-Authenticate": "Bearer"})
    return farmer


def get_owned_animal(animal_id: int, db: Session, farmer: Farmer) -> Animal:
    animal = db.get(Animal, animal_id)
    if animal is None or animal.farmer_id != farmer.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Animal not found")
    return animal

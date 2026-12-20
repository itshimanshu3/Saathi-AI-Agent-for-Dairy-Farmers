"""Demo data: a fictional farmer in Betul (MP) with 10 animals and ~4 months of records.

All dates are relative to "today", so the demo always shows due vaccines, an expected heat,
an overdue pregnancy check and a sharp milk drop (Gauri, last 2 days) for the digest.
A second farmer exists only to prove that accounts cannot see each other's data.

    python -m app.seed            # create tables + demo data (skips if the demo farmer exists)
    python -m app.seed --reset    # drop everything and re-seed (local dev only)
"""

from __future__ import annotations

import argparse
import math
import os
import random
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import db as dbm
from app.config import get_settings
from app.models import Animal, Farmer, FeedPrice, HealthCase, Insemination, MilkRecord, Treatment, Vaccination
from app.security import hash_password
from app.services import ration, reminders
from app.timeutil import today

DEMO_PHONE = "9000000001"
OTHER_PHONE = "9000000002"
DEMO_PASSWORD_ENV = "DEMO_PASSWORD"  # noqa: S105 - name of an env var, not a secret
DEFAULT_DEMO_PASSWORD = "demo1234"  # noqa: S105 - local demo only; refused when APP_ENV=production

# name, name_hi, species, breed, status, lactation, days since calving, peak L/day, fat, weight, dob offset (days)
HERD = [
    ("Gauri", "गौरी", "cow", "Sahiwal x HF", "milking", 3, 75, 12.0, 4.2, 420, 6 * 365),
    ("Lakshmi", "लक्ष्मी", "cow", "Gir", "milking", 2, 120, 9.0, 4.6, 380, 5 * 365),
    ("Kamdhenu", "कामधेनु", "cow", "HF x Desi", "milking", 4, 210, 13.0, 3.8, 450, 8 * 365),
    ("Nandini", "नंदिनी", "cow", "Sahiwal", "milking", 1, 40, 8.0, 4.5, 340, 3 * 365),
    ("Ganga", "गंगा", "cow", "Crossbred", "dry", 3, 290, 10.0, 4.0, 400, 7 * 365),
    ("Shyama", "श्यामा", "cow", "Gir", "heifer", 0, None, 0.0, 0.0, 260, 20 * 30),
    ("Radha", "राधा", "cow", "Sahiwal x HF", "calf", 0, None, 0.0, 0.0, 90, 95),
    ("Bhuri", "भूरी", "buffalo", "Murrah", "milking", 3, 90, 11.0, 7.0, 520, 7 * 365),
    ("Kali", "काली", "buffalo", "Murrah", "milking", 2, 160, 9.5, 6.8, 500, 6 * 365),
    ("Rani", "रानी", "buffalo", "Nili-Ravi", "milking", 1, 30, 8.0, 6.5, 460, 4 * 365),
]

AVAILABLE_FEEDS = ["berseem", "green_maize", "wheat_straw", "paddy_straw", "cattle_feed", "mustard_cake",
                   "maize_grain", "wheat_bran"]


def demo_password() -> str:
    pw = os.environ.get(DEMO_PASSWORD_ENV) or get_settings().demo_password or DEFAULT_DEMO_PASSWORD
    if get_settings().is_production and pw == DEFAULT_DEMO_PASSWORD:
        raise SystemExit("Refusing to seed the default demo password in production. Set DEMO_PASSWORD.")
    return pw


def _wood(dim: int, peak: float, peak_day: int = 50) -> float:
    b, c = 0.2, 0.2 / peak_day
    a = peak / (peak_day ** b * math.exp(-b))
    return a * dim ** b * math.exp(-c * dim)


def _tag(i: int, base: str = "10234567") -> str:
    return f"{base}{4521 + i:04d}"


def seed_milk(db: Session, a: Animal, t: date, peak: float, fat: float, rng: random.Random, days: int = 120,
              drop_last: int = 0, drop_factor: float = 1.0, stop_days_ago: int = 1) -> int:
    n = 0
    calving = a.last_calving_date
    if calving is None:
        return 0
    snf_base = 8.6 if a.species == "cow" else 9.1
    for back in range(days, stop_days_ago - 1, -1):
        d = t - timedelta(days=back)
        dim = (d - calving).days
        if dim < 3:
            continue
        daily = _wood(dim, peak) * rng.uniform(0.94, 1.06)
        if back <= drop_last:
            daily *= drop_factor
        m = round(daily * 0.55, 1)
        e = round(daily * 0.45, 1)
        for session, litres in (("morning", m), ("evening", e)):
            if back == stop_days_ago and session == "evening" and stop_days_ago == 0:
                continue
            db.add(MilkRecord(animal_id=a.id, date=d, session=session, litres=litres,
                              fat_pct=round(fat + rng.uniform(-0.3, 0.3), 1) if back % 7 == 0 else None,
                              snf_pct=round(snf_base + rng.uniform(-0.2, 0.2), 1) if back % 7 == 0 else None, source="seed"))
            n += 1
    return n


def seed_demo(db: Session, t: date | None = None) -> Farmer:
    t = t or today()
    rng = random.Random(42)
    farmer = Farmer(name="Ramesh Yadav", phone=DEMO_PHONE, password_hash=hash_password(demo_password()),
                    village="Chicholi", district="Betul", state="Madhya Pradesh", latitude=21.90, longitude=77.90,
                    language="en", telegram_link_code="DEMO42")
    db.add(farmer)
    db.flush()
    lib = ration.feed_library()
    for code in lib:
        db.add(FeedPrice(farmer_id=farmer.id, feed_code=code, price_per_kg=lib[code]["price_per_kg"],
                         available=code in AVAILABLE_FEEDS))
    animals: dict[str, Animal] = {}
    for i, (name, name_hi, sp, breed, status, lact, dsc, peak, fat, wt, dob) in enumerate(HERD):
        a = Animal(farmer_id=farmer.id, tag_id=_tag(i), name=name, name_hi=name_hi, species=sp, breed=breed, sex="F",
                   date_of_birth=t - timedelta(days=dob), lactation_number=lact, status=status, weight_kg=wt,
                   last_calving_date=(t - timedelta(days=dsc)) if dsc else None)
        db.add(a)
        db.flush()
        animals[name] = a
        if status == "milking":
            seed_milk(db, a, t, peak, fat, rng, drop_last=2 if name == "Gauri" else 0, drop_factor=0.68)
        elif status == "dry":  # milked until dry-off 10 days ago
            seed_milk(db, a, t, peak, fat, rng, days=120, stop_days_ago=10)

    def ins(name: str, days_ago: int, result: str = "pending", checked_ago: int | None = None) -> None:
        a = animals[name]
        db.add(Insemination(animal_id=a.id, date=t - timedelta(days=days_ago), method="AI", bull_or_semen="Sahiwal semen (sexed)",
                            technician="Gopal (MAITRI)", pregnancy_result=result,
                            pregnancy_checked_on=(t - timedelta(days=checked_ago)) if checked_ago else None, source="seed"))

    # breeding situations
    ins("Gauri", 20)                                   # AI 20 days ago -> heat check ~day 21, preg check in 40 days
    animals["Lakshmi"].last_heat_date = t - timedelta(days=20)  # next heat tomorrow
    ins("Kamdhenu", 150, "positive", 90)               # pregnant
    animals["Kamdhenu"].is_pregnant = True
    ins("Ganga", 230, "positive", 170)                 # pregnant, dry, calving in ~50 days
    animals["Ganga"].is_pregnant = True
    animals["Shyama"].last_heat_date = t - timedelta(days=19)  # heifer: heat in ~2 days
    ins("Kali", 62)                                    # pregnancy check overdue by 2 days

    # vaccinations / deworming
    def vac(name: str, code: str, days_ago: int) -> None:
        db.add(Vaccination(animal_id=animals[name].id, vaccine_code=code, kind="deworming" if code == "DEWORM" else "vaccine",
                           date_given=t - timedelta(days=days_ago), source="seed"))

    last_may = date(t.year if t.month >= 6 else t.year - 1, 5, 20)
    for name in ("Gauri", "Lakshmi", "Kamdhenu", "Nandini", "Ganga", "Shyama", "Bhuri", "Kali", "Rani"):
        vac(name, "FMD", 185 if name in ("Lakshmi", "Bhuri") else 150)  # Lakshmi & Bhuri overdue
        vac(name, "LSD", 300)
        vac(name, "DEWORM", 112 if name != "Rani" else 60)               # most due within ~8 days
        db.add(Vaccination(animal_id=animals[name].id, vaccine_code="HS", kind="vaccine", date_given=last_may, source="seed"))
        db.add(Vaccination(animal_id=animals[name].id, vaccine_code="BQ", kind="vaccine", date_given=last_may, source="seed"))
    vac("Shyama", "BRU", 400)
    vac("Radha", "DEWORM", 80)

    # health history
    kali = animals["Kali"]
    db.add(HealthCase(farmer_id=farmer.id, animal_id=kali.id, symptoms=["milk_clots", "udder_swelling"], urgency="vet_24h",
                      reasons=["vet_symptom:udder_swelling"], advice="Udder kept clean; shown to the vet.", status="resolved"))
    db.add(Treatment(animal_id=kali.id, date=t - timedelta(days=40), condition="Mastitis — treated by the vet",
                     treated_by="Dr. Verma, Pashu Chikitsalay Chicholi", source="seed"))
    animals["Bhuri"].notes = f"[{(t - timedelta(days=30)).isoformat()}] Bhuri likes green berseem; gives milk late in the evening."
    db.flush()
    reminders.refresh(db, farmer.id, t)
    return farmer


def seed_other(db: Session, t: date | None = None) -> Farmer:
    t = t or today()
    rng = random.Random(7)
    f = Farmer(name="Sunita Bai", phone=OTHER_PHONE, password_hash=hash_password(demo_password()), village="Multai",
               district="Betul", latitude=21.77, longitude=78.25, language="hi")
    db.add(f)
    db.flush()
    for i, (name, name_hi, sp) in enumerate([("Gauri", "गौरी", "cow"), ("Sundari", "सुंदरी", "buffalo")]):
        a = Animal(farmer_id=f.id, tag_id=_tag(i, "20345678"), name=name, name_hi=name_hi, species=sp, breed="Desi",
                   lactation_number=2, status="milking", weight_kg=350, last_calving_date=t - timedelta(days=60))
        db.add(a)
        db.flush()
        seed_milk(db, a, t, 6.0, 4.5 if sp == "cow" else 7.0, rng, days=30)
    db.flush()
    return f


def run(reset: bool = False, t: date | None = None) -> dict:
    if reset:
        if get_settings().is_production:
            raise SystemExit("--reset is disabled in production")
        dbm.Base.metadata.drop_all(dbm.engine)
    dbm.Base.metadata.create_all(dbm.engine)
    with dbm.SessionLocal() as db:
        existing = db.scalar(select(Farmer).where(Farmer.phone == DEMO_PHONE))
        if existing:
            return {"seeded": False, "reason": "demo farmer already exists", "farmer_id": existing.id}
        f = seed_demo(db, t)
        o = seed_other(db, t)
        db.commit()
        n = db.query(MilkRecord).count()
        return {"seeded": True, "farmer_id": f.id, "other_farmer_id": o.id, "milk_records": n}


def main() -> None:  # pragma: no cover - CLI
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reset", action="store_true", help="drop and recreate all tables first (local dev only)")
    args = ap.parse_args()
    res = run(reset=args.reset)
    print(res)
    if res.get("seeded"):
        print(f"Demo login: phone {DEMO_PHONE} / password from ${DEMO_PASSWORD_ENV} (default '{DEFAULT_DEMO_PASSWORD}' for local use)")


if __name__ == "__main__":  # pragma: no cover
    main()

"""Dashboard, planner (vaccines, breeding), ration, earnings, weather, knowledge, reminders, alerts, settings."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent import memory
from app.agent import responses as R
from app.agent import tools as T
from app.api.auth import farmer_out
from app.api.schemas import FeedPricesIn, PricingIn, ProfileIn, RationIn, ReminderIn
from app.channels import telegram
from app.db import get_db
from app.deps import get_current_farmer, get_owned_animal
from app.models import Alert, Animal, Farmer, FeedPrice, HealthCase, MilkRecord, Reminder
from app.rag.retriever import get_retriever
from app.services import breeding, earnings, ration, reminders, vaccines, weather, yield_monitor
from app.timeutil import today

router = APIRouter(prefix="/api", tags=["farm"])


def _ctx(db: Session, farmer: Farmer) -> T.ToolCtx:
    return T.ToolCtx(db=db, farmer=farmer, today=today(), lang=R.norm(farmer.language))


def _alert_message(a: Alert, lang: str) -> str:
    """Alerts made by the morning digest are re-worded in the farmer's current language."""
    d = a.data or {}
    try:
        if a.kind == "yield_drop":
            return R.t("alert_yield_drop", lang, animal=d["animal_name"], pct=int((d.get("drop_pct") or 0) * 100),
                       recent=d["recent"], base=d["baseline"])
        if a.kind == "heat_stress":
            return R.t("alert_heat_stress", lang, level=R.pick(R.STRESS, d["level"], lang), thi=d["thi"])
        if a.kind == "missing_records":
            return R.t("alert_missing_records", lang, names=", ".join(d["animals"]))
    except (KeyError, TypeError):
        pass
    return a.message


def _alert(a: Alert, names: dict[int, str], lang: str = R.DEFAULT_LANG) -> dict:
    return {"id": a.id, "kind": a.kind, "severity": a.severity, "message": _alert_message(a, lang), "animal_id": a.animal_id,
            "animal_name": names.get(a.animal_id) if a.animal_id else None, "acknowledged": a.acknowledged,
            "created_at": a.created_at.isoformat(), "data": a.data}


# ------------------------------------------------------------------ dashboard
@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    t = today()
    animals = list(db.scalars(select(Animal).where(Animal.farmer_id == farmer.id, Animal.status.notin_(("sold", "dead")))))
    names = {a.id: a.name for a in animals}
    ids = list(names) or [-1]
    counts: dict[str, int] = {}
    for a in animals:
        counts[a.status] = counts.get(a.status, 0) + 1
    start = t - timedelta(days=29)
    rows = db.execute(select(MilkRecord.date, func.sum(MilkRecord.litres)).where(MilkRecord.animal_id.in_(ids), MilkRecord.date >= start)
                      .group_by(MilkRecord.date).order_by(MilkRecord.date)).all()
    trend = [{"date": d.isoformat(), "litres": round(float(v), 1)} for d, v in rows]
    y = t - timedelta(days=1)
    ysum = earnings.summary(db, farmer, y, y)["totals"]
    month = earnings.summary(db, farmer, t.replace(day=1), t)["totals"]
    drops = [r for r in yield_monitor.check_herd(db, farmer.id, t) if r["flagged"]]
    alerts = db.scalars(select(Alert).where(Alert.farmer_id == farmer.id, Alert.acknowledged.is_(False))
                        .order_by(Alert.created_at.desc()).limit(10)).all()
    rems = reminders.pending(db, farmer.id, t, horizon_days=7)
    fc = weather.forecast(farmer.latitude, farmer.longitude, t, farmer.weather_scenario)
    open_cases = db.scalars(select(HealthCase).where(HealthCase.farmer_id == farmer.id, HealthCase.status == "open")
                            .order_by(HealthCase.created_at.desc()).limit(5)).all()
    pending = memory.latest_state(db, farmer.id)
    return {
        "farmer": {"name": farmer.name, "village": farmer.village, "district": farmer.district},
        "today": t.isoformat(),
        "herd": {"total": len(animals), "by_status": counts},
        "milk": {"yesterday_litres": ysum["litres"], "yesterday_income": ysum["income"], "month_litres": month["litres"],
                 "month_income": month["income"], "month_profit": month["profit"], "trend": trend},
        "yield_drops": drops,
        "alerts": [_alert(a, names, R.norm(farmer.language)) for a in alerts],
        "reminders": [reminders.to_dict(r, {a.id: a for a in animals}, R.norm(farmer.language)) for r in rems],
        "weather": {"provider": fc["provider"], "is_mock": fc.get("is_mock", False), "days": fc["days"],
                    "heat_stress": weather.heat_stress_assessment(fc)},
        "open_cases": [{"id": c.id, "animal_id": c.animal_id, "animal_name": names.get(c.animal_id) if c.animal_id else None, "urgency": c.urgency,
                        "symptoms": c.symptoms, "created_at": c.created_at.isoformat()} for c in open_cases],
        "pending_conversation": pending.kind if pending else None,
    }


# ------------------------------------------------------------------ planner
@router.get("/planner/vaccines")
def vaccine_plan(db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    rows = vaccines.plan_for_herd(db, farmer.id, today())
    return {"schedule": vaccines.load_schedule(), "items": rows}


@router.get("/planner/breeding")
def breeding_plan(days: int = Query(60, ge=1, le=365), db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    t = today()
    animals = list(db.scalars(select(Animal).where(Animal.farmer_id == farmer.id, Animal.sex == "F",
                                                   Animal.status.notin_(("sold", "dead", "calf")))))
    return {"calendar": breeding.herd_calendar(db, farmer.id, t, days),
            "animals": [{"animal_id": a.id, **breeding.status_for_animal(db, a, t).to_dict()} for a in animals],
            "constants": breeding.constants()}


# ------------------------------------------------------------------ ration
@router.get("/feeds")
def feeds(db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    lib = ration.feed_library()
    own = {r.feed_code: r for r in db.scalars(select(FeedPrice).where(FeedPrice.farmer_id == farmer.id))}
    items = []
    for code, f in lib.items():
        o = own.get(code)
        items.append({"code": code, **{k: f[k] for k in ("name_en", "name_hi", "type", "dm_pct", "cp_pct", "tdn_pct")},
                      "default_price": f["price_per_kg"], "price_per_kg": o.price_per_kg if o else f["price_per_kg"],
                      "available": o.available if o else True})
    return {"feeds": items}


@router.put("/feeds")
def set_feeds(body: FeedPricesIn, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    lib = ration.feed_library()
    for it in body.items:
        if it.feed_code not in lib:
            raise HTTPException(422, f"unknown feed {it.feed_code}")
        row = db.scalar(select(FeedPrice).where(FeedPrice.farmer_id == farmer.id, FeedPrice.feed_code == it.feed_code))
        if row is None:
            db.add(FeedPrice(farmer_id=farmer.id, feed_code=it.feed_code, price_per_kg=it.price_per_kg, available=it.available))
        else:
            row.price_per_kg, row.available = it.price_per_kg, it.available
    db.commit()
    return feeds(db, farmer)


@router.post("/ration")
def ration_plan(body: RationIn, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    ctx = _ctx(db, farmer)
    name = None
    if body.animal_id is not None:
        name = get_owned_animal(body.animal_id, db, farmer).name
    try:
        plan = T.ration_for(ctx, name, body.weight_kg, body.milk_litres, body.fat_pct, body.months_pregnant, body.save)
    except T.ToolError as e:
        raise HTTPException(422, str(e)) from e
    db.commit()
    return plan


# ------------------------------------------------------------------ earnings / weather / knowledge
@router.get("/earnings")
def earnings_view(start: date | None = None, end: date | None = None, db: Session = Depends(get_db),
                  farmer: Farmer = Depends(get_current_farmer)) -> dict:
    e = end or today()
    s = start or e.replace(day=1)
    if s > e or (e - s).days > 366:
        raise HTTPException(422, "invalid date range (max 1 year)")
    return earnings.summary(db, farmer, s, e)


@router.get("/weather")
def weather_view(farmer: Farmer = Depends(get_current_farmer)) -> dict:
    fc = weather.forecast(farmer.latitude, farmer.longitude, today(), farmer.weather_scenario)
    return {**fc, "heat_stress": weather.heat_stress_assessment(fc)}


@router.get("/knowledge/search")
def knowledge_search(q: str = Query(min_length=2, max_length=200), category: str | None = Query(None, pattern="^(vet|schemes)$"),
                     k: int = Query(5, ge=1, le=10), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    hits = get_retriever().search(q, k=k, category=category)
    return {"query": q, "results": [h.to_dict() for h in hits]}


@router.get("/knowledge/docs")
def knowledge_docs(farmer: Farmer = Depends(get_current_farmer)) -> dict:
    r = get_retriever().ensure()
    docs: dict[str, dict] = {}
    for c in r.chunks:
        d = docs.setdefault(c.doc_id, {"doc_id": c.doc_id, "title": c.title, "category": c.category, "source": c.source, "sections": []})
        d["sections"].append(c.section)
    return {"documents": sorted(docs.values(), key=lambda d: (d["category"], d["title"])), "index": r.info}


# ------------------------------------------------------------------ reminders / alerts
@router.get("/reminders")
def list_reminders(status_: str = Query("pending", alias="status", pattern="^(pending|done|dismissed|all)$"),
                   db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> list[dict]:
    reminders.refresh(db, farmer.id, today())
    db.commit()
    q = select(Reminder).where(Reminder.farmer_id == farmer.id)
    if status_ != "all":
        q = q.where(Reminder.status == status_)
    animals = {a.id: a for a in db.scalars(select(Animal).where(Animal.farmer_id == farmer.id))}
    return [reminders.to_dict(r, animals, R.norm(farmer.language)) for r in db.scalars(q.order_by(Reminder.due_date).limit(200))]


@router.post("/reminders", status_code=201)
def add_reminder(body: ReminderIn, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    if body.animal_id is not None:
        get_owned_animal(body.animal_id, db, farmer)
    r = reminders.add_reminder(db, farmer.id, body.animal_id, "custom", body.due_date, body.title, body.detail,
                               f"custom:{body.animal_id}:{body.due_date}:{body.title[:60]}", created_by="farmer")
    db.commit()
    if r is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Same reminder already exists")
    return reminders.to_dict(r, None, R.norm(farmer.language))


@router.post("/reminders/{reminder_id}/{action}")
def update_reminder(reminder_id: int, action: str, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    if action not in ("done", "dismiss", "reopen"):
        raise HTTPException(404, "unknown action")
    r = db.get(Reminder, reminder_id)
    if r is None or r.farmer_id != farmer.id:
        raise HTTPException(404, "Reminder not found")
    r.status = {"done": "done", "dismiss": "dismissed", "reopen": "pending"}[action]
    db.commit()
    return reminders.to_dict(r, None, R.norm(farmer.language))


@router.get("/alerts")
def list_alerts(include_ack: bool = False, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> list[dict]:
    q = select(Alert).where(Alert.farmer_id == farmer.id)
    if not include_ack:
        q = q.where(Alert.acknowledged.is_(False))
    names = {a.id: a.name for a in db.scalars(select(Animal).where(Animal.farmer_id == farmer.id))}
    return [_alert(a, names, R.norm(farmer.language)) for a in db.scalars(q.order_by(Alert.created_at.desc()).limit(100))]


@router.post("/alerts/{alert_id}/ack")
def ack_alert(alert_id: int, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    a = db.get(Alert, alert_id)
    if a is None or a.farmer_id != farmer.id:
        raise HTTPException(404, "Alert not found")
    a.acknowledged = True
    db.commit()
    return {"id": a.id, "acknowledged": True}


# ------------------------------------------------------------------ settings
@router.put("/settings/profile")
def update_profile(body: ProfileIn, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(farmer, k, v)
    db.commit()
    return farmer_out(farmer)


@router.put("/settings/pricing")
def update_pricing(body: PricingIn, db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    for k, v in body.model_dump().items():
        setattr(farmer, k, v)
    db.commit()
    return farmer_out(farmer)


@router.post("/settings/telegram-code")
def telegram_code(db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> dict:
    farmer.telegram_link_code = telegram.new_link_code()
    db.commit()
    return {"code": farmer.telegram_link_code, "instructions": R.t("telegram_link_help", R.norm(farmer.language), code=farmer.telegram_link_code),
            "bot_configured": telegram.get_settings().telegram_bot_token is not None}


@router.delete("/settings/telegram", status_code=204)
def telegram_unlink(db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> None:
    farmer.telegram_chat_id = None
    db.commit()


@router.delete("/settings/whatsapp", status_code=204)
def whatsapp_unlink(db: Session = Depends(get_db), farmer: Farmer = Depends(get_current_farmer)) -> None:
    """Stop the morning digest on WhatsApp. Messaging again from the registered number reconnects it."""
    farmer.whatsapp_id = None
    farmer.whatsapp_last_inbound_at = None
    db.commit()

"""Optional MCP server: exposes ONE farmer's herd (read-only) to any MCP client (desktop AI assistants, IDEs).

    MCP_FARMER_PHONE=9000000001 python -m app.mcp_server          # stdio transport

Read-only by design: no tool writes records (writes need the farmer's own confirmation in
chat). Choose the farmer with MCP_FARMER_PHONE; the server refuses to start without it.
"""

from __future__ import annotations

import json
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent import tools as T
from app.config import get_settings
from app.db import SessionLocal
from app.models import Farmer
from app.rag.retriever import get_retriever
from app.timeutil import today


def _ctx(db: Session, farmer: Farmer) -> T.ToolCtx:
    return T.ToolCtx(db=db, farmer=farmer, today=today(), channel="mcp")


def herd_overview_for(db: Session, farmer: Farmer) -> str:
    return json.dumps(T.list_animals(_ctx(db, farmer)), ensure_ascii=False, default=str)


def animal_profile_for(db: Session, farmer: Farmer, name: str) -> str:
    try:
        return json.dumps(T.get_animal(_ctx(db, farmer), name), ensure_ascii=False, default=str)
    except T.ToolError as e:
        return json.dumps({"error": str(e)})


def milk_summary_for(db: Session, farmer: Farmer, days: int = 7) -> str:
    days = max(1, min(int(days), 90))
    t = today()
    return json.dumps(T.milk_summary(_ctx(db, farmer), None, (t - timedelta(days=days)).isoformat(), t.isoformat()),
                      ensure_ascii=False, default=str)


def alerts_for(db: Session, farmer: Farmer) -> str:
    ctx = _ctx(db, farmer)
    out = {"yield_drops": [r for r in T.yield_check(ctx) if r["flagged"]], "vaccines_due": T.vaccination_plan(ctx)["due"],
           "breeding_next_14_days": T.breeding_status(ctx, None, 14)["calendar"]}
    return json.dumps(out, ensure_ascii=False, default=str)


def search_guidelines_impl(query: str) -> str:
    hits = get_retriever().search(query[:200], k=3)
    return "\n\n".join(f"## {h.chunk.title} — {h.chunk.section}\n{h.chunk.text}" for h in hits) or "No match."


def _farmer(db: Session) -> Farmer:
    phone = get_settings().mcp_farmer_phone
    f = db.scalar(select(Farmer).where(Farmer.phone == phone)) if phone else None
    if f is None:
        raise RuntimeError("Set MCP_FARMER_PHONE to an existing farmer's phone number")
    return f


def build_server():
    from mcp.server.mcpserver import MCPServer

    server = MCPServer("dairy-farm-agent", instructions="Read-only access to one dairy farmer's herd records and vet guidelines. "
                                                        "Never give medicine names or doses; serious cases go to a vet or the 1962 helpline.")

    def with_db(fn):
        with SessionLocal() as db:
            return fn(db, _farmer(db))

    @server.tool(description="List the farmer's animals with status and 7-day average milk.")
    def herd_overview() -> str:
        return with_db(herd_overview_for)

    @server.tool(description="Full profile of one animal by name or 12-digit tag.")
    def animal_profile(name: str) -> str:
        return with_db(lambda db, f: animal_profile_for(db, f, name))

    @server.tool(description="Milk totals per animal for the last N days (1-90).")
    def milk_summary(days: int = 7) -> str:
        return with_db(lambda db, f: milk_summary_for(db, f, days))

    @server.tool(description="Current alerts: milk drops, due vaccinations, upcoming breeding events.")
    def herd_alerts() -> str:
        return with_db(alerts_for)

    @server.tool(description="Search the veterinary and government-scheme guideline library.")
    def search_guidelines(query: str) -> str:
        return search_guidelines_impl(query)

    return server


if __name__ == "__main__":  # pragma: no cover - needs an MCP client
    with SessionLocal() as _db:
        _farmer(_db)  # fail fast with a clear message
    build_server().run("stdio")

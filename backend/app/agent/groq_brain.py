"""Groq supervisor: a manual tool-use loop over the shared tools.

Groq serves open-weight models (default ``openai/gpt-oss-120b``) behind an OpenAI-compatible
Chat Completions API, so this talks to it with plain ``httpx`` (no extra SDK).

A manual loop because the farmer's yes/no gate must sit between proposing and writing a record,
every tool call must be logged in the agent trace, and the tools run against the local database.

Never raises for API problems: ``BrainUnavailable`` tells the caller to fall back to the offline
brain, so the app keeps working without a key, without network, or when the free quota runs out.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

import httpx

from app.agent import tools as T
from app.config import get_settings

log = logging.getLogger(__name__)

PROMPT_PATH = Path(__file__).parent / "prompts" / "system_prompt.md"


class BrainUnavailable(RuntimeError):
    """The API could not be used (no key, network, quota, outage, bad tool call). Caller falls back offline."""


class BrainRefused(RuntimeError):
    """The model's output was blocked by the provider's content filter."""


class GroqError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status


class ChatClient(Protocol):
    def chat(self, payload: dict[str, Any]) -> dict[str, Any]: ...


_WAIT_RX = re.compile(r"try again in (?:(\d+)m)?([\d.]+)(ms|s)\b")


def _retry_after(r: httpx.Response) -> float | None:
    """Seconds Groq asks us to wait after a 429, from the Retry-After header or the error text."""
    header = r.headers.get("retry-after")
    if header:
        try:
            return float(header)
        except ValueError:
            pass
    m = _WAIT_RX.search(r.text)
    if not m:
        return None
    secs = float(m.group(2)) / (1000 if m.group(3) == "ms" else 1)
    return secs + 60 * int(m.group(1) or 0)


class GroqHTTP:
    """Minimal client for Groq's OpenAI-compatible endpoint. ``transport`` lets tests fake the network.

    The free tier allows only a few thousand tokens per minute, and one Saathi request is ~3,000 tokens.
    When Groq answers 429 with a short wait (per-minute limit), wait and retry, at most twice and at most
    ``max_wait`` seconds each; a long wait (daily limit used up) fails at once, so the offline brain answers.
    """

    def __init__(self, api_key: str, base_url: str, timeout: float = 60.0, transport: httpx.BaseTransport | None = None,
                 max_wait: float = 6.0, sleep: Callable[[float], None] = time.sleep):
        self._http = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout, transport=transport,
                                  headers={"Authorization": f"Bearer {api_key}"})
        self._max_wait, self._sleep = max_wait, sleep

    def chat(self, payload: dict[str, Any]) -> dict[str, Any]:
        for attempt in range(3):
            r = self._http.post("/chat/completions", json=payload)
            if r.status_code != 429 or attempt == 2:
                break
            wait = _retry_after(r)
            if wait is None or wait > self._max_wait:
                break
            log.info("Groq rate limit: waiting %.1fs before retrying", wait)
            self._sleep(wait + 0.25)
        if r.status_code >= 400:
            try:
                err = r.json().get("error", {})
                message = f"{err.get('code') or err.get('type') or ''} {err.get('message') or ''}".strip()
            except ValueError:
                message = r.text[:200]
            raise GroqError(r.status_code, message or r.reason_phrase)
        data: dict[str, Any] = r.json()
        return data


@lru_cache
def system_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


_client: ChatClient | None = None


def set_client(client: ChatClient | None) -> None:
    """Inject a client (tests use a fake)."""
    global _client
    _client = client


def get_client() -> ChatClient:
    global _client
    if _client is None:
        s = get_settings()
        if not s.groq_api_key:
            raise BrainUnavailable("GROQ_API_KEY is not set")
        _client = GroqHTTP(s.groq_api_key, s.groq_base_url)
    return _client


def _tools() -> list[dict]:
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}}
            for t in T.TOOL_SPECS]


def _context_block(ctx: T.ToolCtx) -> str:
    f = ctx.farmer
    herd_line = ", ".join(f"{a.name} ({a.species}, {a.status})" for a in T.animals(ctx)) or "none yet"
    lang = "Hindi (Devanagari script)" if ctx.lang == "hi" else "simple English"
    return (f"Today: {ctx.today.isoformat()} ({ctx.today.strftime('%A')}). Channel: {ctx.channel}.\n"
            f"Farmer: {f.name}, village {f.village or '-'}, district {f.district or '-'}, {f.state or '-'}.\n"
            f"Reply language: {lang}.\nAnimals: {herd_line}.")


def _history(history: list[dict]) -> list[dict]:
    """Recent chat turns as plain text, merged so roles alternate and the list starts with a user turn."""
    msgs: list[dict] = []
    for h in history:
        role = "assistant" if h["role"] == "assistant" else "user"
        text = (h.get("content") or "").strip()
        if not text:
            continue
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n" + text
        else:
            msgs.append({"role": role, "content": text})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    return msgs


def run(ctx: T.ToolCtx, user_text: str, history: list[dict] | None = None, extra_context: str | None = None) -> str:
    """Run one farmer turn through the Groq model. Returns the reply text."""
    s = get_settings()
    client = get_client()
    messages = _history(history or [])
    note = f"[context]\n{_context_block(ctx)}" + (f"\n{extra_context}" if extra_context else "") + "\n[/context]\n\n"
    if messages and messages[-1]["role"] == "user":
        messages[-1]["content"] += "\n\n" + note + user_text
    else:
        messages.append({"role": "user", "content": note + user_text})
    messages.insert(0, {"role": "system", "content": system_prompt()})

    payload: dict[str, Any] = {"model": s.groq_model, "messages": messages, "tools": _tools(), "tool_choice": "auto",
                               "max_completion_tokens": 4096, "temperature": 0.2}
    if s.groq_model.startswith("openai/gpt-oss"):
        payload["reasoning_effort"] = s.llm_effort  # low | medium | high; only the gpt-oss models take it

    for round_no in range(s.llm_max_tool_rounds + 1):
        try:
            data = client.chat(payload)
        except GroqError as e:
            raise BrainUnavailable(str(e)) from e
        except httpx.HTTPError as e:
            raise BrainUnavailable(f"{type(e).__name__}: {e}") from e

        try:
            choice = data["choices"][0]
            msg = choice["message"]
        except (KeyError, IndexError, TypeError) as e:
            raise BrainUnavailable("unexpected response shape") from e
        finish = choice.get("finish_reason")
        ctx.steps.append({"type": "llm", "round": round_no, "stop_reason": finish, "model": data.get("model", s.groq_model),
                          "usage": _usage(data)})
        if finish == "content_filter":
            raise BrainRefused("content_filter")

        calls = msg.get("tool_calls") or []
        if not calls:
            text = (msg.get("content") or "").strip()
            if finish == "length" and not text:
                raise BrainUnavailable("response truncated (max tokens)")
            return text

        messages.append({"role": "assistant", "content": msg.get("content"), "tool_calls": calls})
        for call in calls:
            fn = call.get("function") or {}
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except ValueError:
                out, is_error = "Tool arguments were not valid JSON.", True
            else:
                out, is_error = T.run_tool(ctx, fn.get("name", ""), args if isinstance(args, dict) else {})
            messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": f"ERROR: {out}" if is_error else out})

    ctx.steps.append({"type": "llm_limit", "rounds": s.llm_max_tool_rounds})
    raise BrainUnavailable("tool round limit reached")


def _usage(data: dict) -> dict:
    u = data.get("usage") or {}
    return {k: u[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens") if k in u}


def is_available() -> bool:
    return get_settings().resolved_llm_provider() == "groq"


def describe() -> dict:
    s = get_settings()
    return {"provider": s.resolved_llm_provider(), "model": s.groq_model, "effort": s.llm_effort,
            "max_tool_rounds": s.llm_max_tool_rounds, "tools": [t["name"] for t in T.TOOL_SPECS],
            "prompt_chars": len(system_prompt())}

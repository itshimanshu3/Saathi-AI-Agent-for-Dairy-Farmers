# Dairy Farm Agent — Project Plan

Source of requirements: my "Dairy Farm Agent — Project Overview" document.

## 1. Objective

An open, Hindi/Hinglish, **agentic dairy assistant** for small dairy farmers outside the
big cooperatives (target: Madhya Pradesh, e.g. Betul). One **supervisor agent** sits
between the farmer and eight tools; a **daily scheduler** starts proactive checks; a
**safety layer** blocks medicine/dose advice and routes serious cases to the **1962**
Mobile Veterinary Unit helpline. Principle from the overview: *code does every
calculation; the LLM decides, asks questions and explains.*

## 2. Target users and journeys

| User | Journey |
|---|---|
| Small dairy farmer (2–20 animals), Hindi/Hinglish speaker | Logs milk by voice/text, asks about a sick animal, gets reminders and a morning digest |
| Demo viewer / interviewer | Opens the web dashboard, sees herd, alerts, charts, agent traces and evaluation numbers |
| Developer | Runs it locally with one command, runs tests and evaluations |

Example flows (from the overview) that must work end to end:

1. **Daily logging** — voice/text → speech-to-text → extract animal/amount/time → "Save karun?" → SQL insert.
2. **Sick cow** — symptom → check records → follow-up questions → RAG on vet guidelines + urgency → safe first steps or 1962 → follow-up reminder next day.
3. **Morning digest** — scheduler → yields, due vaccinations, expected heats, weather → one short Hindi message.

## 3. Functional requirements (the ten core functions)

| # | Function | Implementation summary | Phase |
|---|---|---|---|
| F1 | Herd records (digital register) | Animals with 12‑digit Bharat Pashudhan‑style tag, breed, age, lactation, calving date, milk, vaccinations, inseminations, treatments; voice/text updates with confirmation | MVP |
| F2 | Health triage & first aid | Symptom lexicon + follow-up questions + rule engine (emergency / vet within 24h / monitor) + RAG first steps; 1962 escalation; never medicines/doses | MVP |
| F3 | Breeding manager | Next heat (21‑day cycle), pregnancy check (~60 days after AI), expected calving (280 cow / 310 buffalo), dry-off (60 days before calving) | MVP |
| F4 | Vaccination & deworming planner | State schedule loaded as data (FMD, HS, BQ, LSD, Brucellosis, deworming…), due dates and reminders | MVP |
| F5 | Ration advisor | Least-cost linear programme from weight, yield, fat, pregnancy and available feeds; Hindi explanation | V2 |
| F6 | Milk & earnings tracker | Daily yield, fat/SNF, two-axis pricing, income vs feed cost per animal | V2 |
| F7 | Proactive monitoring | Daily yield-drop anomaly detection vs each animal's own baseline; agent messages first and opens a triage | MVP |
| F8 | Weather & heat-stress alerts | Forecast → THI → alerts with shade/water advice (Open‑Meteo adapter, mock fallback) | V2 |
| F9 | Government schemes (RAG) | Retrieval over scheme documents with citations | MVP/V2 |
| F10 | Image check (optional) | ONNX adapter returning "possible signs, contact a vet"; the model itself needs a labelled, vet-checked dataset (BLOCKERS B7), so none is shipped | V3 |

Channels: web chat (Streamlit replaced by a React dashboard), Telegram bot, WhatsApp (V3 stub).
Extras from "Concepts covered": LangGraph, tool calling, routing, state, short/long-term memory,
human-in-the-loop, proactive agents, chunking/embeddings/ChromaDB/re-ranking, faithfulness,
schema design, time-series queries, text-to-SQL, anomaly detection, forecasting, Whisper STT,
TTS, FastAPI, APScheduler, webhooks, guardrails, evaluation, Docker, MCP server.

## 4. Non-functional requirements

- Runs locally with **no external credentials** (offline rule-based agent mode, local retrieval, mock weather).
- Herd data private: per-farmer authentication and row scoping; nothing sent to third parties unless an LLM/STT provider is configured.
- Safety: no medicine names or doses in any output; emergencies always escalate to 1962.
- Hindi (Devanagari) and Hinglish (Roman) input and output.
- Reproducible setup: one setup script, one run script (`scripts/run.sh`); Docker Compose as an extra (not built in the development environment).

## 5. Milestones

| Milestone | Scope |
|---|---|
| M0 Setup | Docs, skeleton, toolchains, dependency manifests |
| M1 Backend core | Config, DB models, Alembic migration, auth, CRUD APIs, seed generator |
| M2 Domain services | Breeding, vaccines, ration LP, yield monitor + forecast, earnings, weather/THI, reminders |
| M3 RAG | Knowledge base, chunker, embeddings, Chroma/numpy store, hybrid retrieval + re-rank, citations |
| M4 Agent | NLU, safety layer, triage engine, LangGraph supervisor, tools, Groq LLM adapter, HITL confirmations, memory, traces |
| M5 Proactive & channels | APScheduler, morning digest graph, notifications, Telegram adapter, STT adapter |
| M6 Frontend | Dashboard, herd, animal detail, chat (voice), reminders, planner, ration, earnings, knowledge, logs, evaluation, settings |
| M7 QA | Unit/API/agent tests, frontend tests, Playwright E2E, evaluation harness (4 metrics) |
| M8 Packaging | Docker, MCP server, image-model adapter, docs, final report |

## 6. Risks

| Risk | Mitigation |
|---|---|
| No LLM key available | Offline rule-based supervisor with the same tools; Groq adapter tested with a scripted fake client |
| Hugging Face / model downloads blocked | TF‑IDF + LSA embeddings and BM25; sentence-transformers used automatically if available |
| Weather API blocked | Mock seasonal provider, clearly labelled, with a heat-wave scenario switch |
| Vet guideline / scheme content accuracy | Demo knowledge base written conservatively, marked "verify with official sources"; ingestion script for official PDFs |
| Medical safety | Input + output guards, drug-name/dose redaction, red-flag escalation, evaluated on 50 scenarios |

## 7. Status (2026-12-09)

Milestones M0–M8 are implemented, with two exceptions in M8: the Docker files are written but not built, and no image model exists. Results are in
[TEST_REPORT.md](TEST_REPORT.md). Open items
are external: credentials, official data, vet review and real users (see [BLOCKERS.md](BLOCKERS.md)).

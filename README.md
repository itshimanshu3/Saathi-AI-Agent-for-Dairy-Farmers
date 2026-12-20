# Saathi: LLM-Powered AgriTech Agent with RAG & Tool Calling

**A Hindi/Hinglish dairy assistant for small farmers.**

Saathi (साथी, "companion") is an agentic dairy assistant for small dairy farmers who are outside
the big cooperatives. It was built for Betul in Madhya Pradesh. A farmer writes or speaks in Hinglish
or Hindi: *"Gauri ne aaj subah 6 litre diya"*, *"Bhuri chara nahi kha rahi"*. One supervisor agent
works out what is needed, calls the right tool, asks before it saves anything, and never gives
medicine names or doses. Serious cases are escalated to the **1962** veterinary helpline.

The rule behind it, from the project overview: **code does every calculation; the agent decides,
asks questions and explains.**

| Dashboard | Sick-cow triage in chat |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Triage](docs/screenshots/chat-triage.png) |
| **Animal page: milk, forecast and baseline** | **Agent logs: every step of every turn** |
| ![Animal](docs/screenshots/animal.png) | ![Agent logs](docs/screenshots/agent-logs.png) |

## What it does

| Area | What works |
|---|---|
| **Daily logging** | Free text or voice → milk / vaccination / AI / calving / treatment records → *"Save karun?"* → saved only after *haan* (or the Haan button) |
| **Sick-cow triage** | Symptom words → follow-up questions → rule engine → **emergency / vet within 24 h / monitor** → safe first steps from the vet guideline library, with the source → follow-up reminder for the next day. Emergencies skip the questions and show *Call 1962*. |
| **Morning digest** | A scheduler at 06:00 IST runs a LangGraph digest: milk drops, follow-ups, heat stress, due vaccines, expected heats → one short Hinglish/Hindi message (web inbox, and Telegram if linked) |
| **Herd register** | Animals with 12-digit Bharat Pashudhan ear-tags, milk records, vaccinations, inseminations, health cases and treatments |
| **Breeding** | Next heat (21 days), pregnancy check (60 days after AI), calving (280 cow / 310 buffalo), dry-off |
| **Vaccines** | Demo Madhya Pradesh schedule (FMD, HS, BQ, LSD, brucellosis, deworming) → due and overdue lists, reminders |
| **Ration** | Least-cost balanced ration (linear programme) from weight, yield, fat and the farmer's feed prices |
| **Milk monitor** | Each animal is compared with her own 14-day normal; sharp drops raise an alert. Wood's lactation curve gives the expected yield. |
| **Earnings** | Income from fat/SNF pricing, feed cost and profit per animal |
| **Weather** | 3-day forecast → temperature-humidity index → heat-stress advice (Open-Meteo, or a clearly labelled mock) |
| **Knowledge** | 27 documents (19 vet, 8 government schemes) searched with hybrid retrieval; answers cite their source |
| **Safety** | Drug names and doses are blocked in input and redacted in output; red-flag symptoms always reach *emergency* and 1962 |
| **Transparency** | Every agent run is logged (route, tools, safety checks) and visible on the *Agent logs* page; evaluation results are on *Evaluation* |

The agent runs **offline by default** with a deterministic rule-based brain, so no key is needed.
With a Groq API key it can instead use a **Groq-hosted model** (default `openai/gpt-oss-120b`) with
the same tools, the same confirmation step and the same safety layer.

## Quick start

You need **Python 3.12+** and **Node.js 20+**. Everything runs on your own machine and listens on
`127.0.0.1` only.

```bash
./scripts/run.sh
```

The first run calls `scripts/setup.sh`. It creates the Python virtualenv, installs the npm
packages, writes a `.env` with a random secret key and demo password, creates the database and
loads demo data. It then builds the web app and starts the server. Open **http://127.0.0.1:8000**
and log in with phone **9000000001** and the demo password that setup printed (it is also in
`.env` as `DEMO_PASSWORD`).

Other commands:

```bash
./scripts/setup.sh
```

One-time setup only; safe to re-run.

```bash
./scripts/dev.sh
```

Development mode: API with auto-reload on :8000 and the Vite dev server on http://127.0.0.1:5173.

```bash
./scripts/test.sh --e2e --evals
```

Every check: lint, type checks, backend and frontend tests, build, migrations, npm audit, the
browser end-to-end tests and the agent evaluation.

### Using Groq instead of the offline brain (optional)

1. Create a free API key at https://console.groq.com/keys.
2. Put it in `.env`: `GROQ_API_KEY=...` (leave `LLM_PROVIDER=auto`, which uses Groq whenever a key is set).
3. Restart with `./scripts/run.sh`. *Settings → System status* then shows `Groq · openai/gpt-oss-120b`.

To try another model, set `GROQ_MODEL` to any Groq model that supports tool use
(https://console.groq.com/docs/models). If Groq fails for a message (bad key, no network, free quota
used up, a malformed tool call), that message is answered by the offline brain instead.

The Groq path is tested against a scripted fake client and a fake network. It has not yet been run
against the real API.

### Connecting WhatsApp (optional)

Farmers message the Saathi WhatsApp number from the mobile number they registered with. Saathi
recognises them by that number, answers in their language, sends Yes / No buttons when it needs an
answer, and sends the 6 AM digest there too (only if the farmer messaged in the last 24 hours, a
WhatsApp rule).

1. At https://developers.facebook.com create an app of type *Business* and add the *WhatsApp* product.
   Meta gives a free test number; add your own mobile as a test recipient.
2. From *WhatsApp → API Setup* copy the access token and the *Phone number ID*; from
   *App settings → Basic* copy the *App secret*. Put them in `.env`:
   `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_APP_SECRET`, and any random
   `WHATSAPP_VERIFY_TOKEN`. Restart.
3. Meta must reach the app over public HTTPS. For a test on your Mac, run a tunnel such as
   `cloudflared tunnel --url http://127.0.0.1:8000` and note the `https://…` address it prints.
4. In *WhatsApp → Configuration → Webhook* enter `https://<that address>/api/whatsapp/webhook` and
   your `WHATSAPP_VERIFY_TOKEN`, press *Verify and save*, then subscribe to the **messages** field.
5. Send "hello" to the test number from your registered mobile.

The test token from step 2 expires after 24 hours; a permanent one comes from a *System user* in
Meta Business settings. Voice notes are answered only when server speech-to-text is on.
Tested against a fake WhatsApp; not yet run against Meta (BLOCKERS.md B8).

### Docker (optional, not yet built)

```bash
docker compose up --build
```

`Dockerfile` and `compose.yaml` are included and publish the app on `127.0.0.1:8000`. They were
**not built or run** during development (no Docker daemon was available), so treat them as a
starting point. The tested path is `./scripts/run.sh`.

## Project layout

```
backend/            FastAPI app (Python 3.13)
  app/agent/        LangGraph turn graph, offline + Groq brains, NLU, triage rules, safety, digest
  app/services/     breeding, vaccines, ration LP, yield monitor, earnings, weather, text-to-SQL, STT, image
  app/rag/          chunker, LSA/BM25 hybrid retrieval, Chroma store, faithfulness check
  app/api/          REST endpoints (OpenAPI at /api/docs)
  app/channels/     Telegram bot, WhatsApp
  app/mcp_server.py read-only MCP server over the herd
  alembic/          database migrations
  data/             knowledge base, vaccine schedule, feed table
  evals/            evaluation sets and runner
  tests/            pytest suite
frontend/           React 19 + TypeScript + Tailwind 4 web app, Vitest tests, Playwright E2E (e2e/)
scripts/            setup, run, dev, test, e2e
docs/screenshots/   images used above
```

## Documentation

| File | Contents |
|---|---|
| [PROJECT_PLAN.md](PROJECT_PLAN.md) | Requirements and roadmap |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Components, agent graphs, data model, security (Mermaid diagrams) |
| [DECISIONS.md](DECISIONS.md) | Assumptions and technical decisions |
| [BLOCKERS.md](BLOCKERS.md) | What real-world use still needs (keys, official data, reviews) and the fallback for each |
| [TEST_REPORT.md](TEST_REPORT.md) | Actual test and evaluation results |

## Important limits

- **Not a vet.** Triage rules and the knowledge base were written from public extension material
  and have **not been reviewed by a veterinarian**. On a held-out set, written after tuning, the
  first clean run got 53 % of triage levels right. See TEST_REPORT.md before trusting the
  numbers.
- The vaccination schedule is a demo and must be checked against the state's official schedule.
- Demo data is synthetic; "Ramesh Yadav" and his herd are invented.

# Architecture

Saathi is one Python process (FastAPI) that serves the REST API, the built React app, the agent and
the scheduler, with SQLite (or PostgreSQL) for data and a local Chroma index for retrieval. Nothing
leaves the machine unless an optional provider is configured: Groq, Open-Meteo, Telegram or
WhatsApp.

## 1. System context

```mermaid
flowchart LR
  farmer([Farmer<br/>web / phone browser]) -->|HTTPS · JWT| spa[React app<br/>served by FastAPI]
  tg([Farmer on Telegram]) -->|webhook + secret header| api
  spa -->|/api/*| api[FastAPI API]
  api --> agent[Agent<br/>LangGraph turn graph]
  sched[APScheduler<br/>06:00 IST] --> digest[Digest graph]
  agent --> tools[Tools]
  digest --> tools
  tools --> db[(SQLite / PostgreSQL)]
  tools --> rag[(Chroma index<br/>27 docs, 186 chunks)]
  tools --> svc[Domain services<br/>breeding · vaccines · ration LP · yield · earnings · weather]
  agent -. optional .-> groq[[Groq API<br/>openai/gpt-oss-120b]]
  svc -. optional .-> meteo[[Open-Meteo]]
  digest -. optional .-> tgapi[[Telegram Bot API]]
  mcp[MCP server<br/>read-only] --> db
```

Dotted lines are optional integrations. Each has a working local fallback: the offline brain, mock
weather, and the web inbox.

## 2. Backend components

| Layer | Modules | Responsibility |
|---|---|---|
| API | `app/api/{auth,herd,agent,farm,webhooks}.py` | 39 REST paths (`/api/docs`); request validation with Pydantic; every query scoped to the signed-in farmer |
| Agent | `app/agent/graph.py` | Turn graph: load context → input guard → route → confirm / triage / emergency / medicine / supervisor → output guard → persist |
| Brains | `offline_brain.py`, `groq_brain.py` | Same tool set. Offline = NLU + rules + templates (default). Groq = manual Chat Completions tool-use loop. |
| Language | `nlu.py`, `lexicon.py`, `responses.py` | Hinglish/Devanagari parsing (animals, litres, sessions, dates, symptoms, yes/no/unsure); reply templates in both scripts |
| Triage | `triage.py` | Rule engine: red flags → emergency; symptom combinations → vet_24h / monitor; question plan per symptom; unclear complaints default to vet_24h |
| Safety | `safety.py` | Input: medicine/dose requests are refused, emergencies are detected. Output: drug names and doses redacted, 1962 forced on emergencies, "not a vet" line |
| Memory | `memory.py` | Short-term: last messages. Pending confirmations and triage sessions in `conversation_states` (survive restarts, expire). Long-term: the herd records. |
| Digest | `digest.py`, `scheduler.py` | Morning graph per farmer, de-duplicated per day; APScheduler cron at 06:00 Asia/Kolkata |
| Services | `app/services/*` | Breeding dates, vaccine plan, ration LP (`scipy.optimize.linprog`), yield anomaly + Wood's curve, earnings, THI, sandboxed text-to-SQL, STT adapter, image adapter |
| RAG | `app/rag/*` | Markdown/PDF chunking, TF-IDF→LSA embeddings, Chroma (NumPy fallback), BM25, reciprocal-rank fusion, re-rank, citation, faithfulness scoring |
| Channels | `app/channels/telegram.py`, `whatsapp.py` | Telegram webhook with secret header, link codes, Haan/Nahi keyboard. WhatsApp Cloud API: signed webhook (`X-Hub-Signature-256`), farmer found by registered number, reply buttons, duplicate deliveries skipped, replies sent in a background task, digest only inside the 24-hour window |
| MCP | `app/mcp_server.py` | Read-only MCP tools (herd overview, animal profile, milk summary, alerts, guideline search) for one configured farmer |

## 3. Agent turn graph

```mermaid
flowchart TD
  S([message]) --> LC[load_context<br/>farmer, herd, pending state]
  LC --> IG[input_guard<br/>medicine request? emergency words?]
  IG --> R{route}
  R -->|bare yes/no to a pending 'Save karun?'| C[confirm<br/>write records or cancel]
  R -->|answer to a triage question| T[triage_followup<br/>next question or final urgency]
  R -->|red-flag symptoms| E[emergency<br/>no questions · Call 1962]
  R -->|asks for drugs / doses| M[medicine<br/>refuse · see a vet]
  R -->|anything else| SV[supervisor<br/>offline brain or Groq + tools]
  C --> OG[output_guard<br/>redact drugs/doses · force 1962 · confirm-dropped note]
  T --> OG
  E --> OG
  M --> OG
  SV --> OG
  OG --> P[persist<br/>messages · agent_runs trace]
  P --> X([reply + actions])
```

Routing rules worth knowing:

- A pending confirmation is answered only by a **bare** yes/no. A new task (*"Bhuri chara nahi kha
  rahi"*) drops the pending save and says so, instead of reading *nahi* as "don't save".
- *"Pata nahi"* / *"शायद"* is "unsure", never "no", so an unknown answer cannot lower urgency.
- The emergency path never calls the model.

### Human in the loop

```mermaid
sequenceDiagram
  actor F as Farmer
  participant A as Agent
  participant DB as Database
  F->>A: Gauri ne aaj subah 6 litre diya
  A->>A: extract records (NLU or Groq propose_records)
  A->>DB: store pending action (conversation_states, expires)
  A-->>F: Gauri — aaj subah: 6 L. Save karun? [Haan] [Nahi]
  F->>A: haan
  A->>DB: insert milk_records (only now)
  A-->>F: ✅ Save ho gaya
```

### Sick-cow triage

```mermaid
sequenceDiagram
  actor F as Farmer
  participant A as Agent
  participant TR as Triage rules
  participant K as Knowledge (RAG)
  participant DB as Database
  F->>A: Lakshmi chara nahi kha rahi
  A->>TR: symptoms {not_eating}
  TR-->>A: not final · ask q_fever
  A-->>F: Kya use bukhar hai? [Haan] [Nahi] [Pata nahi]
  F->>A: haan
  A->>TR: {not_eating, fever}
  TR-->>A: ask q_breathing … until final
  A->>K: first steps for these symptoms
  K-->>A: chunks + source
  A->>DB: health_case + follow-up reminder (tomorrow)
  A-->>F: ⚠️ Vet within 24h · first steps · source · Call 1962 · "main vet nahi hoon"
```

### Groq mode

`groq_brain.py` runs a manual tool-use loop against Groq's OpenAI-compatible Chat Completions API
(`https://api.groq.com/openai/v1`, plain `httpx`, no SDK):

- Model `GROQ_MODEL` (default `openai/gpt-oss-120b`); for `openai/gpt-oss-*` models, `reasoning_effort` = `LLM_EFFORT` (default `medium`).
- The 13 tools in `tools.py` are sent as OpenAI-style function tools; tool results go back as `role: tool` messages.
- A content-filter stop is logged as a refusal. At most `LLM_MAX_TOOL_ROUNDS` tool rounds.

Record-changing tools only create a pending action, so the confirmation step is the same as offline.
The final urgency is the more severe of the model's and the rule engine's. On a network, auth, quota
(HTTP 429), malformed-tool-call (HTTP 400) or other API error the turn falls back to the offline brain.

A manual loop was chosen over Managed Agents because the design needs a self-hosted LangGraph
graph, local SQL tools, a human-in-the-loop gate and safety checks around every turn (DECISIONS.md #13).

## 4. Morning digest graph

```mermaid
flowchart LR
  A[refresh_reminders] --> B[yield_monitor<br/>alerts + opens triage for drops]
  B --> C[planner<br/>follow-ups · vaccines · heats · calving]
  C --> D[weather<br/>THI → heat stress]
  D --> E[milk<br/>yesterday's total]
  E --> F[compose<br/>short Hinglish/Hindi message]
  F --> G[deliver<br/>web inbox · Telegram if linked]
```

The scheduler runs the graph for every farmer at 06:00 IST. A farmer gets at most one digest a day,
and *Settings → Run digest now* forces one.

## 5. Data model

```mermaid
erDiagram
  FARMERS ||--o{ ANIMALS : owns
  FARMERS ||--o{ MESSAGES : "chat history"
  FARMERS ||--o{ AGENT_RUNS : "traces"
  FARMERS ||--o{ CONVERSATION_STATES : "pending confirm / triage"
  FARMERS ||--o{ REMINDERS : has
  FARMERS ||--o{ ALERTS : has
  FARMERS ||--o{ FEED_PRICES : sets
  FARMERS ||--o{ RATION_PLANS : saves
  ANIMALS ||--o{ MILK_RECORDS : gives
  ANIMALS ||--o{ VACCINATIONS : receives
  ANIMALS ||--o{ INSEMINATIONS : has
  ANIMALS ||--o{ HEALTH_CASES : has
  ANIMALS ||--o{ TREATMENTS : has
  HEALTH_CASES ||--o{ TREATMENTS : "recorded under"
  FARMERS {
    int id PK
    string phone UK
    string password_hash
    string language "hinglish | hi"
    float price_per_kg_fat
    float price_per_kg_snf
    string telegram_chat_id
  }
  ANIMALS {
    int id PK
    int farmer_id FK
    string tag_id UK "12-digit Bharat Pashudhan"
    string species "cow | buffalo"
    string status
    date last_calving_date
  }
  MILK_RECORDS {
    int id PK
    int animal_id FK
    date date
    string session "morning | evening"
    float litres
    float fat_pct
  }
  HEALTH_CASES {
    int id PK
    int animal_id FK
    string urgency "emergency | vet_24h | monitor"
    json symptoms
    string status
  }
```

There are 14 tables, managed by Alembic (`backend/alembic`).

- `python -m app.migrate` brings any database to the current schema: empty → upgrade; created by
  `create_all` → stamp; Alembic-managed → upgrade.
- Timestamps are stored in UTC and always read back timezone-aware (`UTCDateTime`), so the API
  sends `+00:00`. Calendar "today" is Asia/Kolkata.

## 6. Retrieval (RAG)

```mermaid
flowchart LR
  Q[question] --> X[Hinglish symptom glossary<br/>query expansion]
  X --> D[dense: TF-IDF→LSA<br/>Chroma cosine]
  X --> S[sparse: BM25]
  D --> F[reciprocal-rank fusion]
  S --> F
  F --> RR[re-rank: term coverage,<br/>section relevance]
  RR --> A[answer from top chunk<br/>+ citation]
  A --> FT[faithfulness check<br/>answer tokens ⊂ sources]
```

The index is rebuilt automatically when a file under `backend/data/knowledge/{vet,schemes}`
changes (content fingerprint). `.md`, `.txt` and `.pdf` files are loaded. If
`sentence-transformers` is installed with a model, it replaces LSA for the dense side.

## 7. Frontend

React 19, TypeScript 7, Vite 8, Tailwind CSS 4, TanStack Query 5, react-router 7, Recharts 3.

- **Pages**: login/register, dashboard, chat, herd, animal (milk / health / breeding / vaccines),
  reminders, planner, ration, earnings, knowledge, agent logs, evaluation, settings, 404.
  All are lazy-loaded behind an auth guard.
- **Data**: `lib/api.ts` is the only `fetch` wrapper. It turns FastAPI errors into readable
  sentences, and a 401 with a stored token signs the user out. Queries do not retry 4xx errors.
- **States**: each page has loading skeletons, empty states with a next step, and error states
  with retry.
- **Charts**: one validated palette (light/dark), a legend for two or more series, and a table
  view on every chart. Urgency and status are always shown with an icon and words, never colour
  alone.
- **Responsive**: a sidebar on desktop; on phones a drawer plus a bottom bar. The E2E suite checks
  that no page is wider than a Pixel 7 screen.
- **Voice**: browser speech recognition (`hi-IN`) for input and speechSynthesis for "read aloud".

## 8. Security

| Concern | Mechanism |
|---|---|
| Authentication | Phone + password. Passwords are hashed with bcrypt; tokens are JWT HS256 with a 7-day default expiry. |
| Brute force | Login is throttled: 5 failures per phone and IP in 5 minutes returns 429 |
| Authorization | Every query filters by `farmer_id`, so another farmer's animal returns 404 (tested in API and E2E) |
| Text-to-SQL | Exactly one `SELECT`, parsed with sqlglot. It may only reference farmer-scoped CTEs that shadow the real tables, runs on a read-only connection, and has a row limit. |
| Input validation | Pydantic schemas (12-digit tag, ranges, enums, lengths). The client mirrors them. Image uploads are limited to 5 MB and checked by magic bytes. |
| Secrets | Secrets come only from `.env` or the environment, which are git-ignored. `setup.sh` generates a random `SECRET_KEY` and demo password, and `.env` is mode 600. Production refuses the dev secret and the placeholder webhook secrets. |
| Headers | CSP (`script-src 'self'`, `frame-ancestors 'none'`), `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy` |
| CORS | Only listed origins, no credentials |
| Webhooks | Telegram needs the secret header; a chat is linked only with a one-time code from Settings |
| Network exposure | All scripts bind 127.0.0.1. Compose publishes on 127.0.0.1 only. |
| Data sharing | Chroma telemetry is off. Weather sends only farm coordinates. Groq receives messages only when you configure a key. |
| Medical safety | Input and output guards, and red flags always escalate (section 3) |

## 9. Errors, logging and monitoring

- Every agent turn writes an `agent_runs` row: route, intent, mode, each step (NLU, tool calls with
  inputs and outputs, safety checks, fallbacks) and duration. It is visible on *Agent logs*.
- Groq failures (auth, network, quota, content filter, round limit) are logged as steps, and the turn falls back
  to the offline brain.
- `/api/health` is used for liveness and `/api/system/status` for the brain, RAG index,
  scheduler, weather provider, STT and image model.
- The application logs to stdout through the standard `logging` module (`LOG_LEVEL`).

## 10. Local deployment

```mermaid
flowchart LR
  subgraph machine[Your machine]
    run[scripts/run.sh] --> build[vite build → frontend/dist]
    run --> mig[python -m app.migrate]
    run --> seed[python -m app.seed]
    run --> uv[uvicorn 127.0.0.1:8000<br/>API + SPA + scheduler]
    uv --> sqlite[(backend/data/dairy.db)]
    uv --> idx[(backend/data/index)]
  end
```

Development uses `scripts/dev.sh`: uvicorn `--reload` plus the Vite dev server on :5173, which
proxies `/api`. Docker (`Dockerfile`, `compose.yaml`) is provided but has not been built yet.

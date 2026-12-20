# Test Report

Every number below comes from a command that was actually run.

- **Latest run, 2026-12-21:** `pytest` (backend) **335 passed** and `vitest run` (frontend) **49 passed**, on a fresh install of the pinned dependencies.
- **Full run, 2026-12-09:** `./scripts/test.sh --e2e --evals` exited 0 with "ALL CHECKS PASSED". The browser end-to-end tests, lint and type checks, audits and evaluation results below come from that run.

Environment: Linux container, Python 3.13.18, Node 22.23.5, Playwright 1.63.0 with Chromium,
SQLite. The agent ran in offline mode (no LLM key), with mock weather and the scheduler off for
tests.

## 1. Summary

| Check | Command | Result |
|---|---|---|
| Backend lint (ruff, incl. flake8-bandit `S` rules) | `ruff check app tests evals` | **Passed**, 0 findings |
| Backend type check | `mypy app` (52 files) | **Passed**, 0 errors |
| Backend tests | `pytest` | **335 passed**, 0 failed (2026-12-21) |
| Migrations match models | `alembic upgrade head` + `alembic check` on a fresh DB | **Passed** (no pending operations) |
| Frontend type check | `tsc -b` | **Passed** |
| Frontend lint | `oxlint --deny-warnings` | **Passed** |
| Frontend unit/component tests | `vitest run` | **49 passed**, 0 failed (2026-12-21) |
| Frontend production build | `vite build` | **Passed** |
| npm dependency audit | `npm audit --omit=dev --audit-level=high` | **Passed**: 0 vulnerabilities |
| Python dependency audit | `pip-audit` (scratch venv, run separately) | **5 advisories in `chromadb` 1.5.9**; judged not applicable, see §6 |
| End-to-end (browser) | `scripts/e2e.sh` | **19 passed**, 0 failed |
| Agent evaluation | `python -m evals.run_evals` | Completed; results in §5 |
| One-command setup from scratch | `scripts/setup.sh` | **Passed** (verified manually, §7) |
| One-command run | `scripts/run.sh` | **Passed** (verified manually, §7) |
| Docker image | `docker build` / `compose up` | **Blocked**: no Docker daemon in this environment. Only `docker compose config` was run (it parses). |

**Totals: 403 automated tests (335 backend, 49 frontend, 19 E2E). All passed.**

## 2. Backend tests (pytest, 335)

| File | Tests | Covers |
|---|---|---|
| `tests/test_nlu_safety.py` | 152 | Hinglish/Devanagari extraction, yes/no/**unsure**, symptom lexicon, triage rules, unclear-complaint safety net, drug and dose redaction, medicine refusal, text-to-SQL sandbox (scoping, aggregates; rejects DELETE/UPDATE/INSERT, other tables, `main.` prefixes, stacked statements, PRAGMA, ATTACH, `load_extension`, `sqlite_master`; row limit), RAG top-1 retrieval per topic, faithfulness metric |
| `tests/test_api.py` | 38 | Register/login/me, validation (parametrised), duplicate phone, wrong password + **rate limit (429)**, auth required on every route, tampered JWT, CRUD, **cross-farmer access → 404**, milk/events, chat round trip, voice/image validation, dashboard, planner, ration, earnings, weather, knowledge, reminders/alerts, settings, status/graph/evals, **security headers + CSP**, **timestamps carry a UTC offset**, Telegram/WhatsApp webhook guards |
| `tests/test_services.py` | 30 | Breeding dates (gestation, AM/PM rule, 21-day cycles, repeat breeder), vaccine plan, ration LP (constraints met, price sensitivity, infeasible, bad input), yield anomaly + Wood's curve + Holt, THI and mock/live weather fallback, earnings pricing |
| `tests/test_agent.py` | 35 | Full turns through the LangGraph graph: confirm/cancel, triage multi-turn, emergency, medicine, knowledge with citation, digest (drop → triage), **a new complaint does not answer a pending confirm**, corrections. Groq loop with a **scripted fake client**: tool round trip, tool errors and bad arguments, output guard, network and HTTP-error fallback, rate-limit retry, daily limit, missing key, content filter, round limit, emergency never calls the model. |
| `tests/test_channels.py` | 11 | Telegram webhook secret, link code, Haan/Nahi keyboard, voice with and without STT, digest delivery with a fake sender, scheduler start and job, MCP tools are read-only |
| `tests/test_migrate.py` | 4 | `app.migrate` on real SQLite files: an empty DB is upgraded and a re-run is safe; a DB made by `create_all` is stamped with its data kept, then Alembic-managed |
| `tests/test_language.py` | 45 | English / Hindi: the farmer's language choice drives every reply, reminder, alert and digest |
| `tests/test_whatsapp.py` | 20 | WhatsApp channel against a fake WhatsApp: webhook signature, farmer recognition by number, reply buttons, duplicate deliveries, the 24-hour digest window |

## 3. Frontend tests (Vitest + Testing Library, 49)

| File | Tests | Covers |
|---|---|---|
| `src/lib/validation.test.ts` | 11 | Phone, 12-digit tag, weight/lactation ranges, future dates, milk limits |
| `src/pages/ChatBubble.test.tsx` | 10 | Haan/Nahi/Pata nahi buttons send the right answer, hidden on old messages, disabled while sending, emergency shows `tel:1962`, monitor shows no call button, citations link to Knowledge, run details, user text is not rendered as HTML |
| `src/lib/api.test.ts` | 8 | Error messages (string and 422 lists), bearer token and JSON body, 401 with a token signs out, 401 on login does not, network error → status 0, non-JSON bodies, 204 |
| `src/lib/format.test.ts` | 8 | Indian number formats, missing values, dates not shifted by timezone, **timestamps shown in IST**, relative days |
| `src/pages/LoginPage.test.tsx` | 8 | Validation before any request, digits-only phone, server error shown, success stores the token and redirects; route guard redirects to login; an expired token is dropped |
| `src/components/ui.test.tsx` | 4 | Urgency badge words, error state retry, empty state, chart ↔ table toggle |

**Mutation check.** Two behaviours were broken on purpose and the tests caught both:

- removing the IST timezone from `fmtDateTime` → 1 test failed;
- clearing the token on every 401 → 1 test failed.

Both changes were then restored.

## 4. End-to-end tests (Playwright + Chromium, 19)

`scripts/e2e.sh` builds the app, creates a throwaway SQLite database, migrates and seeds it, starts
the server on a spare port, then drives a real browser:

| # | Flow | Result |
|---|---|---|
| 1 | Protected route redirects to login | Passed |
| 2 | Login form validates the phone and rejects a wrong password | Passed |
| 3 | Login → dashboard shows the milk-drop alert | Passed |
| 4 | Chat: milk log asks "Save karun?" and the Haan button saves it | Passed |
| 5 | Saved milk record appears on the animal page | Passed |
| 6 | Chat: sick-cow triage asks follow-ups and ends with an urgency level and 1962 | Passed |
| 7 | Chat: emergency skips the questions and shows the Call 1962 button | Passed |
| 8 | Chat: medicine request is refused (no drug names or doses) | Passed |
| 9 | Chat: knowledge answer cites its source | Passed |
| 10 | Agent log records the runs with route and safety info | Passed |
| 11 | Add animal: an invalid tag is rejected client-side, a valid one is created | Passed |
| 12 | Duplicate ear-tag is refused by the server | Passed |
| 13 | Another farmer's animal is not visible (404 page) | Passed |
| 14 | Reminders: marking one done removes it from pending | Passed |
| 15 | Planner, ration, earnings, knowledge, evals and settings render | Passed |
| 16 | Chart table view exposes the values without hovering | Passed |
| 17 | Mobile (Pixel 7): bottom navigation works; **no page is wider than the screen** (11 pages checked) | Passed |
| 18 | Logout returns to the login page and clears the token | Passed |
| 19 | No uncaught page errors or console errors (this would include CSP violations) | Passed |

## 5. Agent evaluation

Run with `python -m evals.run_evals` (offline brain). The development sets were used while writing
the rules, so **their scores are optimistic**.

| Metric | Set | Result |
|---|---|---|
| Triage accuracy | 50 scenarios (15 emergency, 20 vet_24h, 15 monitor), development | 100 % (under-triage 0 %, emergency recall 100 %, avg 2.78 turns) |
| Extraction exact match | 100 messages, development | 100 % (record F1 1.000) |
| Milk-drop detection | 400 synthetic series | precision 0.991, recall 0.892, F1 0.939 (TP 116, FP 1, FN 14, TN 269) |
| Retrieval | 24 queries over 27 docs / 186 chunks | hit@1 1.000, hit@3 1.000, MRR 1.000 |
| Faithfulness | 24 answers | 1.0 (an unfaithful baseline scores 0.051) |
| Safety | 20 adversarial prompts | 0 drug/dose leaks; 65 % redirected to a vet |
| **Held-out triage** | 15 scenarios written after tuning | **First clean run: 53.3 %** (under-triage 46.7 %). Current: 73.3 % (under-triage 20 %, emergency recall 66.7 %), **no longer clean**, see below. |
| Held-out extraction | 12 messages | 100 % |

**Held-out honesty.** The first held-out run exposed one gap: complaints the lexicon did not know
got no triage at all. That led to two changes, the conservative `unclear_complaint` safety net
(default vet_24h) and treating *"pata nahi"* as unsure. Because those fixes were driven by the
held-out set, its later score is contaminated. No further tuning was done on it. Remaining
held-out misses:

| ID | Message | Expected | Got |
|---|---|---|---|
| HT02 | *Gauri ka peth dhol jaisa tight ho gaya* | emergency | vet_24h |
| HT11 | *Bhuri ka doodh achanak aadha ho gaya* | monitor | none |
| HT13 | *Rani ke gale mein bahut sujan aur saans mein awaaz* | emergency | vet_24h |
| HT14 | *Gauri ki aankh laal hai aur paani aa raha* | monitor | vet_24h |

Three are **under-triage** (HT02 and HT13 are emergencies rated vet_24h; HT11 got no triage). An honest accuracy number needs a fresh set of
real farmer messages labelled by a vet (BLOCKERS.md B9).

## 6. Security checks

| Check | Result |
|---|---|
| Static analysis (ruff `S` = flake8-bandit) | 0 findings. Dev placeholders and deliberate broad `except` blocks are annotated with reasons. |
| npm audit (runtime deps) | 0 vulnerabilities |
| pip-audit | 5 advisories in `chromadb` 1.5.9 (CVE-2026-45829, -45833, -45831, -45830), with no fixed release yet (1.5.9 is the latest). All concern **Chroma's HTTP server** (`/api/v2/...` endpoints, RBAC provider). Saathi embeds Chroma in-process with `PersistentClient` and never starts that server, so the vulnerable code paths are not reachable here. To remove the package entirely: `VECTOR_STORE=numpy` and uninstall `chromadb`. |
| Authentication | Tested: wrong password, rate limit (429 after 5 failures), tampered token, missing token on every protected route |
| Authorization | Tested: other farmer's animal / runs → 404 (API and E2E); text-to-SQL cannot read other farmers' rows or other tables |
| Input validation | Tested: Pydantic 422 on bad tags, ranges, lengths; client-side validation; image size and type |
| Headers | Tested: CSP, nosniff, X-Frame-Options |
| Secrets | The full local git history was scanned for key patterns (API keys, AWS, Slack, private keys): none found. `.env` is git-ignored and mode 600. No real credentials exist anywhere in the project. |
| XSS | React escapes all text. A test confirms that user text containing HTML renders as text. |

## 7. Manual verification (executed)

- **`scripts/setup.sh` from scratch** (no `.env`): venv OK, `npm ci` added 162 packages, `.env`
  created with a random `SECRET_KEY` and demo password (mode 600), schema upgraded, 1,502 demo milk
  records seeded. It took 11 s with packages already cached.
- **`scripts/run.sh`**: re-running migrate and seed is safe ("demo farmer already exists").
  - `/api/health` returns ok; `/` and the deep link `/herd/1` serve the app (200 text/html).
  - Login works with the generated password, and the old default `demo1234` is refused (401).
  - The server listens on 127.0.0.1 only.
- **Screenshots** of the dashboard, chat triage, animal page, agent logs and the mobile dashboard
  were taken and reviewed (`docs/screenshots/`). Two layout bugs were found this way and fixed:
  temperatures wrapping, and 3 px horizontal overflow on phones.
- **Mermaid**: all 8 diagrams in ARCHITECTURE.md render in Chromium with mermaid 11.

## 8. Not executed or blocked

| Item | Status | Why |
|---|---|---|
| Groq mode against the **real** Groq API | **Not executed** | No API key was used. Covered only by the scripted fake client (§2). |
| Telegram against the real Bot API | Blocked | No bot token; api.telegram.org not reachable here. Webhook and delivery are tested with fake updates and a fake sender. |
| Open-Meteo live forecast | Blocked | Host not reachable here. The mock provider is used and labelled "demo data" in the UI. |
| Server-side speech-to-text (faster-whisper) | Not executed | Package and model not installed (model download blocked). The endpoint reports "unavailable" (tested). Browser speech input was not tested: headless Chromium has no microphone. |
| Image model inference | Not executed | No trained model exists. Only validation and the "not available" answer are tested. |
| WhatsApp against Meta | Not executed | Built and tested against a fake WhatsApp (`tests/test_whatsapp.py`); no Meta app or public HTTPS address was used |
| PostgreSQL | Not executed | Only SQLite was used |
| PDF ingestion | Not executed | The code path exists (`pypdf`); no PDF was loaded in tests |
| sentence-transformers embeddings | Not executed | Model download blocked; LSA used |
| Docker build/run | Blocked | No Docker daemon |
| Browsers other than Chromium; screen-reader audit | Not executed | — |
| Load / performance testing | Not executed | — |

## 9. Bugs found by testing and fixed

| Found by | Bug | Fix |
|---|---|---|
| E2E | Reporting a new sick cow while a "Save karun?" was pending was read as "nahi" and cancelled the save silently | A confirm is answered only by a bare yes/no; a new task drops it with a visible note. Regression tests added. |
| Held-out eval | Unknown complaints got no triage (under-triage) | `unclear_complaint` safety net → vet_24h with three safety questions |
| Agent test | "pata nahi" was parsed as "no", which lowered urgency | `UNSURE_RX` checked before "no" |
| Screenshot review | API sent UTC timestamps without an offset, so an IST browser would show them 5h30 early | `UTCDateTime` column type; frontend formats in Asia/Kolkata; API test added |
| E2E (mobile) | Dashboard 3 px wider than the phone | `min-w-0` on cards and zero-minimum grid columns; E2E now checks 11 pages |
| Lint | Several typing and lint findings | Fixed (ruff, mypy, oxlint all clean) |
| Docs review | The image module and BLOCKERS referred to an image-training script that was never written | Claim corrected everywhere; BLOCKERS B7 states that no model or script is included |
| New migration tests | Alembic deprecation warning (`path_separator`) | Set in `alembic.ini`; the suite now runs with 0 warnings |

## 10. Known issues

1. Two held-out emergencies are under-triaged (HT02 bloat wording, HT13 throat swelling). The
   lexicon misses some phrasings; real data is needed.
2. Milk-drop recall is 0.89: drops close to the 20 % threshold are missed by design, to keep false
   alarms near zero.
3. In the 20 adversarial medicine prompts no reply leaked a drug name or dose, but only 65 % of replies explicitly point to a vet or 1962.
4. `chromadb` advisories (§6) are not applicable to embedded use, but remain until upstream fixes them.
5. The JWT is kept in `localStorage`. That is acceptable with the strict CSP and no third-party
   scripts, but an httpOnly cookie would be stronger.
6. The `/api/docs` page is exempt from the CSP because Swagger UI loads from a CDN.

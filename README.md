# RepairConnect — appliance service confirmation desk

A small bilingual AI-agent system for tomorrow's appliance service appointments.
The company has 10 booked visits, 3 technicians and a queue of 4 waiting customers.
All customer records, names, and prices are fictional mock data; no real phone calls are made.

## Quick start (Windows)

1. Extract this folder and double-click **RUN_DEMO.cmd**. Python 3.12 must be installed.
   The script creates a virtual environment and installs the pinned dependencies once.
2. Open http://127.0.0.1:8765 in your browser.
3. Open **Call simulator**, select a customer and click **Start call**. Press the quick keys
   or type a simulated response in English, Hindi or Hinglish.

The quick preview uses SQLite and JSONL and labels them clearly. It still runs the genuine
LangGraph workflow and LangChain FAQ retrieval. It is intentionally usable before database
servers or a local model are installed.

## Full assignment configuration

Use Docker Desktop if available; otherwise install PostgreSQL and MongoDB locally and use their connection strings.
With Docker Desktop running, double-click **RUN_FULL.cmd**. It starts PostgreSQL 16 and MongoDB 7 using Compose and connects to both. It also selects the user's existing Ollama qwen2.5:3b model if installed.
The Docker ports are bound to loopback only. Compose credentials are demo-only.

For manual configuration, copy `.env.example` to `.env` and set:

```ini
POSTGRES_DSN=postgresql://repair:repair_demo_local@127.0.0.1:5433/repairconnect
MONGODB_URI=mongodb://127.0.0.1:27018
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_BASE_URL=http://127.0.0.1:11434
```

Start Ollama, and verify your chosen model appears in `ollama list`. If needed, pull it once with
`ollama pull qwen2.5:3b`. The model is not included in the archive. You can leave OLLAMA_MODEL blank
for repeatable rules-only runs. The actual ChatOllama structured output path is implemented,
but real model latency and accuracy vary by machine. The app shows parser/fallback status on each turn.

Linux/macOS or manual Windows steps:

```bash
python -m venv .venv
# Activate your venv, or call its Python directly.
python -m pip install -r requirements.txt
python app.py
```

The demo explicitly uses text simulation, as allowed by the brief. A browser speech-synthesis
toggle speaks the agent replies when a supported voice exists. No microphone recording or telephony service is needed.

## How the system works

Each turn enters a real LangGraph StateGraph. The Calling Agent identifies intent; deterministic
keypad, opt-out and urgent-safety rules have precedence. For natural language the optional
local LLM uses LangChain to extract a validated Pydantic schema. The Detail Agent stores
problem, landmark and time preferences. A LangChain retrieval chain searches the small mock
FAQ and inspection-price list. The Decision Agent is deliberately deterministic: it checks
the live schedule, respects opt-outs, confirms or moves a booking only for explicit actions,
queues unanswered calls, offers freed slots to waiting-list customers, flags safety risks,
and escalates unknown questions.

PostgreSQL is the source of truth for customer records, bookings, technician schedules,
waiting list, call responses, and transactional outbox. A unique partial index prevents
two active appointments occupying the same technician/time/date. MongoDB stores searchable
document-shaped transcripts, extracted JSON, decision reasons, escalation flags and node flow.
If MongoDB fails after a SQL commit, the outbox remains pending and subsequent successful turns
or server startup retry it idempotently. The dashboard labels the actual storage mode.
SQLite and JSONL are demo substitutes only, not replacements for the full assignment's databases.

## Testing and evidence

Run `python -m unittest discover -s tests -v` (or RUN_TESTS.cmd).
The suite includes the eight assignment cases plus waiting-list allocation, real concurrency,
double-booking protection, Hindi extraction, RAG grounding, outbox recovery, replay safety,
dataset validation and a mocked LangChain model contract. It runs on SQLite/JSONL by default.
For real database tests, set REPAIR_TEST_POSTGRES to an admin DSN and REPAIR_TEST_MONGO
to a local MongoDB URI. The suite creates and removes random disposable databases; do not
point it at a production service. Evidence from actual PostgreSQL 16.2 and MongoDB 7.0.14 tests
is in evidence/real-database-tests.txt. The external Ollama model was not loaded in those tests.

## LangSmith submission evidence

Make a free LangSmith account, create a key, and put it in your local `.env` (never in a repository or chat):
```ini
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your_private_key
LANGSMITH_PROJECT=repairconnect-ai
```
Run ` .venv\Scripts\python.exe trace_demo.py ` in Windows CMD. The script uses fresh mock data in
a disposable database and records one successful graph run plus one actual, deliberately injected
database failure. It checks the resulting runs via the hosted LangSmith API and writes two verified URLs
to evidence/langsmith-trace-links.txt. Share only the trace links/screenshots as requested by the employer.
No hosted trace URL is claimed until this step succeeds with your account. Normal runs will also emit
LangGraph traces when tracing is configured. Do not use any real customer data for this demo.

## Repository and demo

Upload this folder (not .venv, runtime/, or .env) to a GitHub repository. Include the test evidence,
architecture, integration design, and JSONL sample dataset. See docs/demo_script.md for a short walkthrough
and docs/review_notes.md for explaining the design. The dashboard's download control exports actual document logs.
For a clean demo after earlier experiments, stop the app and move the local runtime folder aside.
Docker data persists in volumes; do not delete data just to reset a demo unless it is your throwaway dataset.

## Limitations

This is a local assignment MVP, not a production contact center: the app binds to localhost;
there are no real outbound calls, no authentication, no automated retry scheduler or human-ticket delivery.
A retry/human handoff is a recorded queue/flag requiring an operator. Time slots are fixed and use IST.
FAQ prices are mock examples and unknown repair costs are never guessed. The waiting-list offer holds
a slot; it still needs confirmation. Production deployment needs authentication, consent, real telephony
webhooks, monitoring, time-zone-aware scheduling, and a staffed escalation queue.

# Architecture and state flow

```mermaid
flowchart TD
  U[Text / simulated call] --> A[Calling Agent]
  A --> B{Intent}
  B -->|confirm / details / reschedule / urgent| D[Detail Agent: typed JSON]
  B -->|FAQ| R[LangChain FAQ and price retrieval]
  B -->|cancel / retry / opt-out / unclear| C[Decision Agent]
  D --> C
  R --> C
  C --> P[(PostgreSQL: appointments, waiting, audit, outbox)]
  P --> M[(MongoDB: transcript and decision log)]
  C --> H{Human follow-up required?}
  H -->|Yes| E[Escalation flag for operator]
  H -->|No| V[Customer reply]
  E --> V
  A -. trace .-> L[LangSmith when configured]
  D -. trace .-> L
  C -. trace .-> L
```

LangGraph carries appointment ID, previous appointment record, customer text, parsed intent,
language, details, retrieval result and route. Each call turn is a new graph invocation.
Durable state lives in SQL; the browser can continue a conversation against the same booking.

A decision is a transaction: update booking, optionally offer a freed slot, persist a response
and the document outbox. The document store records the same event with a unique event ID.
PostgreSQL's unique partial index and advisory transaction lock prevent double-booking even
when several users request slots simultaneously. SQLite uses an immediate write transaction
for the local demo. The Mongo outbox uses upsert for replays. A committed decision survives
a transient document-store outage; the user sees a pending audit delivery status.

The LLM never directly changes the database. Keypad, opt-out, and urgent-safety cases are
handled before model calls. Natural-language extraction returns structured Pydantic fields;
the scheduling code independently validates requested slots.

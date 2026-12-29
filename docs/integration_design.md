# Integration design — existing booking platform

**Scope:** proposed production integration, not an implemented telephony connection. The working demo
exposes local JSON API endpoints and uses mock records.

| Direction | Proposed endpoint / event | Purpose |
|---|---|---|
| Booking platform → assistant | GET /v1/visits?date=YYYY-MM-DD | Fetch tomorrow's eligible visits with consent |
| Telephony → assistant | POST /v1/webhooks/call-events | Answer, keypad, speech, timeout and hang-up events |
| Assistant → booking platform | PATCH /v1/visits/{id} | Write confirmed, cancelled or rescheduled status |
| Assistant → booking platform | POST /v1/waiting-list/offers | Offer released slot to eligible waiting customer |
| Assistant → human service desk | POST /v1/escalations | Send urgent/unknown/unclear cases with reason |
| Local demo | GET /api/state, POST /api/start, POST /api/turn | Inspect and exercise the same graph without telephony |

**Authentication:** validate provider webhook signatures using the configured callback secret, use
short-lived service credentials over HTTPS, authorize writes by role, and validate inputs against a schema.
Do not store unnecessary contact or payment information; retain transcripts only with consent and a defined policy.

**Data model:** PostgreSQL tables customers, technicians, appointments, waiting_list, call_responses
and event_outbox; technician schedules are derived from active appointments by date and technician.
MongoDB call_events documents carry event_id, appointment_id, customer_text, intent, language,
details, flow, action, reason, reply, human_handoff where applicable, and created_at.
A shared event ID is the correlation key. The SQL response and outbox row are part of one transaction.

**Failure handling:** retry transient webhook or MongoDB failures with bounded exponential backoff;
use provider event IDs for idempotency; never retry an opted-out customer; after retry limits,
send cases to the human queue. Use optimistic booking versions at external systems and the local
unique slot constraint. Keep failed jobs in a dead-letter queue; an operator can reconcile bookings
using correlation IDs. When the LLM times out, use guarded rules or a human handoff rather than guess.
Real calls require an approved provider, opt-in, consent and do-not-call handling.

```mermaid
sequenceDiagram
  participant T as Telephony provider
  participant A as Assistant API
  participant G as LangGraph
  participant P as Booking/SQL
  participant M as MongoDB
  T->>A: Signed event + event_id
  A->>G: Validated turn
  G->>P: Atomic decision and outbox
  P-->>G: Booking result
  G->>M: Upsert audit event
  G-->>A: Reply or escalation
  A-->>T: Customer-facing response
```

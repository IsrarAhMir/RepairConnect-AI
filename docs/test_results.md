# Assignment test results

The following checks were executed against the actual LangGraph implementation and real
PostgreSQL 16.2 and MongoDB 7.0.14. See `evidence/real-database-tests.txt` for the final command output.
These are expected-versus-observed assertions in the automated suite, not manually fabricated scores.

| Case | Customer behaviour | Observed result |
|---|---|---|
| 1 | Presses 1 | Appointment confirmed; asks for appliance problem. |
| 2 | Does not answer | Retry status recorded; existing slot held. |
| 3 | Confirms, then says they will not be home | Confirmation reversed to pending; asks whether to cancel or reschedule. |
| 4 | Asks for sometime after lunch | Exact available alternatives offered; no implicit booking change. |
| 5 | Requests the fully occupied 10:30 slot | Slot-full action; alternatives shown; existing slot held. |
| 6 | Reports a burning smell | Urgent safety guidance and human handoff; escalated status recorded. |
| 7 | Asks unknown repair cost | RAG returns no grounded price; human follow-up recorded. |
| 8 | Asks never to be called again | Persistent opt-out; later call attempts blocked. |

Additional tests cover cancellation and waiting-list offers, idempotent event replay, valid
rescheduling, Hinglish/Hindi details, known FAQ answers and mock diagnostic fee, invalid inputs,
double-booking constraint, document-store outage recovery, concurrent rescheduling,
12-line JSONL structure and LangChain model contract/fallback. The actual Ollama HTTP client
contract is tested against a local mock endpoint; model inference quality is not claimed.

Browser evidence: the Chromium smoke test confirms navigation, call submission, detail extraction,
log inspection, technician filtering, waiting list and mobile width. The demonstration video
uses captured live application screens on the real databases, with explanatory captions.

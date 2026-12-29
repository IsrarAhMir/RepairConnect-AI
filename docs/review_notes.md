# Review preparation

**Why LangGraph?** It provides explicit state, named nodes and conditional routing.
The graph is easier to explain and test than a single large prompt.

**Why LangChain?** ChatOllama and ChatPromptTemplate support natural-language intent and structured
Pydantic extraction. RunnableLambda and Document build a lightweight grounded FAQ retrieval chain.
The demo uses lexical retrieval because the knowledge base is very small.

**Why PostgreSQL and MongoDB?** Scheduling requires relational integrity and atomic changes.
Flexible conversational records and differing extracted fields fit document storage.

**How does cancellation work?** Status changes to cancelled; within the same transaction a priority
waiting-list customer is selected, a new offered appointment is created and their queue status is updated.

**How do you protect the schedule?** Slots are approved only if exact and available; a unique active
technician/date/slot index protects data even in concurrent requests. Retries use idempotent event IDs.

**What if the AI is wrong or offline?** Guarded rules, explicit structured fields, and deterministic
decision logic prevent uncontrolled changes. Unclear customer responses go to a person. The parser
label makes model/fallback status visible.

**What does RAG solve?** The assistant searches known company facts before giving a grounded response.
It does not invent unknown repair costs; it escalates. The FAQ price example is a mock inspection fee.

**What about a failed LangSmith trace?** The evidence script injects a database write exception into
a real graph call in an isolated demo, and validates its hosted run. It is a deliberate fault test.

**What is not implemented?** Real telephony, automatic scheduled retries, an external production
booking platform and a staffed human queue. The assignment permits simulation and asks for a design
rather than the external integration itself.

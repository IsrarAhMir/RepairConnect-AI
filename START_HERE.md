# Start here — RepairConnect submission

## Fastest route
1. Extract the folder. Double-click RUN_DEMO.cmd to open the application on localhost.
2. Use RUN_FULL.cmd instead if Docker Desktop is running; this enables the real PostgreSQL and MongoDB services.
   The existing Ollama qwen2.5:3b model is selected when available.
3. Put your private LangSmith API key in .env (copy .env.example), set LANGSMITH_TRACING=true,
   then double-click MAKE_TRACES.cmd. It generates two genuine hosted traces in a disposable
   dataset, verifies them, and saves the links. Do not submit your key.
4. Upload the source folder to GitHub (excluding .venv, .env and runtime). Submit the repository URL,
   the enclosed 3-minute demo video, the architecture diagram, integration design, test evidence,
   JSONL samples, and your two trace links. See docs/review_notes.md to prepare for the review.

The archive includes verified real-database test output, browser smoke-test evidence, actual app
screens, source, and documentation. The video is a silent, captioned walkthrough using captured
live screens rather than a real telephone call. No hosted trace link has been fabricated.

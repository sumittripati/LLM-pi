# Triage v1

Triage classifies English, Hindi, and Hinglish customer messages and writes one validated JSON object per message to stdout. Use a customer ID to persist conversation context between messages and CLI runs.

## Run

Create a virtual environment, install the dependencies, and copy the settings template. Set `OPENAI_API_KEY` in `.env` before running the live CLI.

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\venv\Scripts\python.exe triage.py --customer demo
.\venv\Scripts\python.exe triage.py --customer demo --message "Where is order 4471?" --no-stream
```

If `.env` already exists, merge in any missing settings. The template uses ₹85 per USD. Set one `USD_TO_INR` value in your local file. In interactive mode, submit a blank message to exit. Omit the customer ID in single-message mode for stateless classification. Use `--no-cache` to disable caching and `--new-turn` to explicitly submit a repeated message as a separate customer turn.

By default, the CLI receives the structured completion as API chunks, validates the assembled JSON, and flushes the validated suggested reply to stderr in parts. Use `--no-stream` to skip the reply preview and request a single completion. Spam results carry a skip-reply status.

## Project layout

| Location | Responsibility |
| --- | --- |
| `triage.py` | CLI, per-message budget, state and cache integration |
| `services/classifier.py`, `models/schemas.py`, `utils/json_utils.py` | Completion, Markdown fence cleanup, strict Pydantic validation, one repair attempt |
| `prompts/triage_v1.txt`, `prompts/repair.txt`, `prompts/summarize.txt` | Production prompts, including three classification examples |
| `storage/conversation.py`, `services/context_manager.py` | Per-customer history, last 10 complete turns, rolling summary |
| `storage/cache.py`, `services/model_router.py` | Persistent SHA-256 cache and economy/strong model routing |
| `utils/cost_tracker.py` | Token usage and price estimates by model and operation |
| `evaluate.py`, `docs/failures.md` | Two-pass experiment and failure behavior |

The CLI auto-generates `data/conversations.json` and, when caching is enabled, `data/cache.json`. Existing SQLite history and cached results migrate on startup. Usage is recorded in `data/costs.csv`. Historical P1 costs are in `archive/p1/costs.csv`. Run the standalone streaming example with `python -m examples.stream_demo`.

A cached stateless message or an immediate replay of a customer's latest message takes zero API calls. The key includes customer, context, model, prompts, and schema. Entries expire after one day by default. The latest customer replay does not add a duplicate turn. Use `--new-turn` when the customer intentionally sends the same text again.

Routine classification uses the economy model. Complex messages and repair calls use the strong model. Summarization uses the economy model when budget remains. With the default two-call budget, classification has priority and gets one repair attempt when the output is malformed. If the budget is exhausted when an old turn needs trimming, a bounded local summary keeps recent customer excerpts. If repair fails, the result has confidence `0.0` and is flagged for human review. These results are excluded from the cache.

## Day 36 experiment

```powershell
.\venv\Scripts\python.exe evaluate.py
.\venv\Scripts\python.exe evaluate.py --output data/evaluation.json
```

| 100 messages per pass | Cache enabled | Cache disabled |
| --- | ---: | ---: |
| Validated results | 100 | 100 |
| Crashes | 0 | 0 |
| Human-review fallbacks | 2 | 2 |
| Cache hits | 39 (39.00%) | 0 |
| Metered fixture calls | 68 | 110 |
| Estimated USD | $0.04711885 | $0.07163695 |
| Estimated INR | ₹4.00510225 | ₹6.08914075 |

**Estimated cost saving was 34.23%.** Both passes used scripted model output and simulated token counts priced with the configured rates. The workload covers fenced JSON, invalid JSON, invalid fields, truncation, missing choices, failed repair, repeated requests, and 12 turns for a single customer. The fixture checks that the cache makes zero calls on hits, both passes return identical results, and history retains 10 turns plus a summary. The live smoke test could not connect from the development environment. In a network-enabled environment, `evaluate.py --live` repeats both passes with live API usage and produces billable requests.

### Blank-file rebuild

Create an empty `classifier_rebuild.py` and rebuild the classifier without opening `services/classifier.py`. Start with a callable that returns raw text and a finish reason. Write the code to clean fences, validate against `TriageResult`, retry once on invalid output within budget, then return a validated zero-confidence result if the repair fails. Check plain JSON, fenced JSON, invalid JSON followed by valid output, two invalid outputs, and a first response that exhausted the call budget. Check the call count as well as the result for each case.

## Reply Desk API

Install requirements, then run the API and UI in separate terminals with the project environment activated.

```powershell
python -m uvicorn server:app --port 8000
python -m streamlit run desk_ui.py
```

Open the UI at http://localhost:8501 and the interactive API documentation at http://localhost:8000/docs. GET /health checks service availability. POST /classify accepts a message and an optional customer_id. POST /batch accepts a messages array and returns ordered per-item results. Empty messages or batches return 400. Messages above 4,000 characters and batches above ten items return 413.

Set OPENAI_API_KEY on the API service. CORS_ORIGINS accepts comma-separated browser origins. MAX_CONCURRENT_REQUESTS defaults to ten. Set REPLY_DESK_API_URL on the UI service to the API origin. For deployment, use a persistent volume for the data directory and a single API instance with this local JSON backend. The Streamlit UI displays the validated reply incrementally after the JSON response arrives.

Run `python -m unittest discover -s tests` for offline HTTP checks. Run `python benchmark.py` for the cache-disabled, ten-message experiment. With a simulated 150 ms provider delay, serial classification took 1.86 seconds and concurrent classification took 0.21 seconds, an 8.73× speedup using unrounded timings. Both processed ten messages successfully. The optional `--live` flag makes paid provider requests.

### Request guard and reply streaming

Run `python -m uvicorn api:app` and `python -m streamlit run app.py` in separate terminals. The streaming UI uses API_BASE_URL, defaulting to http://127.0.0.1:8000. POST /classify/stream accepts the classify request and emits newline-delimited JSON events: classification, delta, then done or error. Stateless cache misses can incur a second model call to draft the streamed reply. Conversation requests reuse the reply saved in history.

MAX_MESSAGE_LENGTH, MAX_BATCH_SIZE and MAX_BODY_BYTES default to 4000 characters, 10 messages and 262144 bytes. RATE_LIMIT_REQUESTS and RATE_LIMIT_WINDOW_SECONDS default to 20 POST requests per client IP per 60 seconds, shared across the three paid routes within each server process. A 429 includes Retry-After. ALLOWED_ORIGINS lists the permitted browser origins, and MAX_CONCURRENT_REQUESTS sets the shared model concurrency limit. Errors include a request ID also returned in X-Request-ID.

# App module (Member 4): API, pipeline, replies and web page

**Interfaces:** [integration.md](integration.md), I1, I2 and I7.

## What it does

| File | Responsibility |
|---|---|
| `app/api.py` | FastAPI endpoints, request validation, error handling |
| `app/pipeline.py` | One turn (NLU → dialogue → reply) and the wiring of all modules |
| `app/responses.py` | Reply templates |
| `app/static/index.html` | Chat page, role selector, status badges, readiness panel |
| `app/transcripts.py` | Runs every scenario and saves the transcripts |
| `tests/app/` | HTTP and reply tests |

## Key design points

- **No unearned success:** the status word in a reply comes from `ActionResult.status`, tested for every code and status.
- **An unexpected error says "cannot confirm"**, because the failure could happen after a commit.
- **The page shows only backend data.** The earlier browser-only mock mode was removed, since it could show "succeeded" with nothing saved.
- Endpoints are plain `def`, so database and model work runs in worker threads.

## Run and demonstrate

```bash
uvicorn wildlife.app.api:app --app-dir src      # http://127.0.0.1:8000
python -m pytest tests/app -v
python -m wildlife.app.transcripts
```

## A technical problem worth explaining

The first version of the page and API answered from hard-coded sample data. Replacing it meant
making the response format the only thing the page depends on, so the real pipeline could be
connected behind `POST /chat` without changing the page's message handling.

## Limitations

- No authentication or rate limiting; intended for local demonstration.
- Replies are templates, so they are repetitive.

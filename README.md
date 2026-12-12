# Wildlife Rehabilitation and Release-Readiness Coordinator

**BITS Pilani WILP · Conversational AI (S1-26_AIMLCZG521) · Assignment 1, Phase I · Group 61**

A conversational assistant for a wildlife rescue centre. Staff register rescued animals, record observations (weights, flight or mobility tests, feeding, notes) and ask about release readiness in plain English. Fixed rules in the application, not the language model, decide whether a release recommendation is allowed. A recommendation is **blocked** while any of five mandatory readiness checks is open, waits for a **veterinarian's approval**, and the physical release is reported only as a **simulation**.

All data is synthetic. Nothing in this project is veterinary guidance.

## What it does

| Use case | Example | Result |
|---|---|---|
| UC1 Register an intake, asking only for what is missing | "We just got an injured barn owl, weighs 310 grams." | Asks for date, reason and target weight, then `Succeeded: barn owl registered as BRD-0007` |
| UC2 Record observations across turns | "Update BRD-0007, weight is 365 g today." → "It also passed the flight test." | "it" is resolved to BRD-0007 |
| UC3 Check readiness | "Is the owl ready to go?" | Five checks (C1–C5), each with PASS/OPEN and the reason |
| UC4 Block an early release | "Recommend BRD-0007 for release, we need the cage." | `Failed: release recommendation blocked… Open checks: …` |
| UC5 Veterinary clearance | Vet: "I clear MAM-0003." | Saved only for the veterinarian role |
| UC6 Recommend and approve | "Recommend MAM-0003 for release." → vet: "Approve it." | `Pending approval`, then `Succeeded` + `Simulated: no physical release` |

Negative scenarios N1–N6 (unknown animal, invalid value, ambiguous reference, out-of-scope request, unwritable database, setback after clearance) are described in [docs/problem_definition.md](docs/problem_definition.md).

## Architecture
![High Level Architecture](ConversationalAI/docs/high_level_architecture.jpg)

```text
Browser chat page ──POST /chat──► FastAPI (app/api.py)
                                     │
                                     ▼
                       Pipeline.run_turn (app/pipeline.py)
   ┌──────────────┬────────────────────┬─────────────────────┬────────────────┐
   │ NLU          │ Dialogue manager   │ Domain service      │ Responses      │
   │ nlu/         │ dialogue/          │ domain/             │ app/responses  │
   │ preprocess → │ session state,     │ readiness rules     │ templates;     │
   │ entities →   │ slot filling,      │ C1–C5, actions,     │ status word    │
   │ rules → MiniLM│ context, clarify, │ roles, transactions │ from the       │
   │ encoder      │ confirm            │                     │ backend result │
   └──────────────┴────────────────────┴──────────┬──────────┴────────────────┘
                                                   ▼
                                     SQLite: animals, observations, clearances,
                                     recommendations, audit log, sessions
```

The modules talk only through the types in [src/wildlife/contracts.py](src/wildlife/contracts.py). Diagrams, data flows, the state machine, the technology decision table and the interface descriptions are in [docs/architecture.md](docs/architecture.md). NLU design and its evaluation are in [docs/nlu.md](docs/nlu.md), the web page in [docs/app.md](docs/app.md), and tests and results in [docs/testing.md](docs/testing.md).

## Prerequisites

- Python **3.12** (tested with 3.12.14)
- About 2 GB of disk for PyTorch and sentence-transformers
- Internet access on the first run only, to download `sentence-transformers/all-MiniLM-L6-v2` (about 90 MB). Without it, set `WILDLIFE_USE_ENCODER=0` and the assistant runs on rules only.
- No API keys or credentials are needed.

## Setup

```bash
python3.12 -m venv .venv
# macOS / Linux / Prayogshala
.venv/bin/python -m pip install -r requirements.txt
# Windows
.venv\Scripts\python -m pip install -r requirements.txt

cp .env.example .env     # optional: the defaults work without it
```

Settings are read from environment variables. [.env.example](.env.example) lists them: database path, read-only mode for scenario N5, seeding, encoder on/off, model and threshold, and log level.

## Run

```bash
# Web chat and API on http://127.0.0.1:8000/  (API docs at /docs)
.venv/bin/uvicorn wildlife.app.api:app --app-dir src

# Rules only (no model download, or on PCs where PyTorch is blocked)
WILDLIFE_USE_ENCODER=0 .venv/bin/uvicorn wildlife.app.api:app --app-dir src

# Scenario N5: the database cannot be written
WILDLIFE_DB_READONLY=1 .venv/bin/uvicorn wildlife.app.api:app --app-dir src
```

On Windows PowerShell use `.venv\Scripts\uvicorn` and set variables with `$env:WILDLIFE_USE_ENCODER="0"` first.

The database `data/wildlife.db` is created and seeded with five synthetic animals on start-up. To reset it: `python -m wildlife.domain.seed --reset` (with `PYTHONPATH=src`).

### Expected input and output

`POST /chat` takes `{"session_id": "...", "role": "caretaker" | "veterinarian" | "coordinator", "message": "..."}`:

```bash
curl -s localhost:8000/chat -H "Content-Type: application/json" \
  -d '{"session_id":"demo","role":"coordinator","message":"Recommend BRD-0006 for release"}'
```

```json
{
  "reply": "Failed: release recommendation blocked for BRD-0006. Open checks: Target weight (185 g of 200 g); Flight test (failed on 2026-12-09); Independent feeding (no assessment); Veterinary clearance (not granted). No recommendation was created.",
  "results": [{"status": "failed", "code": "release_blocked"}],
  "current_animal_id": "BRD-0006"
}
```

Every action result has exactly one status: `succeeded`, `simulated`, `failed` or `pending_approval`. Other endpoints: `GET /health`, `GET /animals`, `GET /animals/{id}` (record plus the five readiness checks).

## Tests, transcripts and metrics

```bash
python -m pytest -q                                   # 259 tests: NLU, domain, replies, API, scenarios
PYTHONPATH=src python -m wildlife.app.transcripts --trace   # evidence/transcripts/UC1..N6.md
PYTHONPATH=src python -m wildlife.app.metrics --repeats 5   # evidence/metrics/metrics.md (O1–O6)
PYTHONPATH=src python -m wildlife.nlu.evaluate --data tests/data/nlu_eval.json   # intent accuracy
```

| Objective | Target | Result |
|---|---|---|
| O1 recommendations while a check is open | 0 | 0 |
| O2 replies claiming a success that did not happen | 0 | 0 in 210 turns |
| O3 intent accuracy (77 utterances) | ≥ 90% | 93.5% with encoder; 87.0% rules only |
| O4 earlier information reused without asking again | 100% | 10/10 |
| O5 use cases completed | UC1–UC6 | 6/6 (and N1–N6) |
| O6 median response time | < 3 s | about 9 ms per turn on a laptop CPU |

Details, the expected-vs-actual test table and the conversational-quality checks are in [docs/testing.md](docs/testing.md).

## Repository layout

```text
src/wildlife/
  contracts.py        shared types between the four modules
  nlu/                preprocessing, entities, intent rules, encoder fallback, evaluation
  dialogue/           session state, context resolution, dialogue manager
  domain/             SQLite schema, repository, readiness rules, actions, seed data
  app/                FastAPI, pipeline, reply templates, web page, transcripts, metrics
tests/                nlu/, domain/, app/, scenarios/, data/ (labelled utterances)
evidence/             transcripts/, nlu/, metrics/  (generated by the commands above)
docs/                 problem_definition, architecture, nlu, app, testing
CONTRIBUTIONS.md      member ownership matrix      STREAM_LINK.txt   video link
```

## Limitations

- The role selector simulates users; it is not authentication.
- Release is simulated; there are no external actions or notifications.
- Readiness thresholds are synthetic demonstration values.
- Without the encoder, paraphrases with no keyword are not understood (the user is asked to rephrase; nothing changes).
- English only; one SQLite file; three animal groups.

The full list, with unsuccessful cases, is in [docs/testing.md](docs/testing.md), section 8. The Phase II extension (species-guideline retrieval with citations, milestone analytics, veterinary review workflow, release approval tools) is in [docs/problem_definition.md](docs/problem_definition.md), section 13.

## Team and ownership

| Member | Module | Main files |
|---|---|---|
| 1 | Input preprocessing, intent and entity handling (NLU) | `src/wildlife/nlu/`, `tests/nlu/` |
| 2 | Dialogue state, multi-turn context and clarification | `src/wildlife/dialogue/` |
| 3 | Data model, SQLite, readiness rules and tool actions | `src/wildlife/domain/` |
| 4 | Response generation, API, web interface and test harness | `src/wildlife/app/`, `tests/app/` |

Names, registration numbers, commits and video timestamps are in [CONTRIBUTIONS.md](CONTRIBUTIONS.md).

## AI assistance

AI coding assistants were used during development, as allowed by the course rules. Each member lists their own use in [CONTRIBUTIONS.md](CONTRIBUTIONS.md). Every submitted file has been read, run and tested by its credited author.

## References

- Reimers, N. and Gurevych, I. (2019). *Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks.* EMNLP.
- `sentence-transformers/all-MiniLM-L6-v2`, Hugging Face model card.
- FastAPI, Pydantic, SQLite and pytest documentation.

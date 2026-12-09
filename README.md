# Wildlife Rehabilitation and Release-Readiness Coordinator

AIMLCZG521 Conversational AI, Assignment 1 Phase I, Group 61.

A text assistant for recording rescued animals and their progress. It answers whether an animal
is ready for release, and fixed rules block a release recommendation while any mandatory check
is open. All data is synthetic, and no physical release is ever carried out.

## Architecture

```text
web page → app (API, pipeline) → nlu → dialogue → domain → SQLite
                     ↑                      │
                     └──── response templates ┘
```

| Module | Folder | Guide |
|---|---|---|
| Language understanding (Member 1) | `src/wildlife/nlu/` | [docs/nlu.md](docs/nlu.md) |
| Dialogue (Member 2) | `src/wildlife/dialogue/` | [docs/dialogue.md](docs/dialogue.md) |
| Domain and storage (Member 3) | `src/wildlife/domain/` | [docs/domain.md](docs/domain.md) |
| App and interface (Member 4) | `src/wildlife/app/` | [docs/app.md](docs/app.md) |
| Shared types | `src/wildlife/contracts.py` | [docs/integration.md](docs/integration.md) |

Design: [docs/architecture.md](docs/architecture.md). Requirements: [docs/problem_definition.md](docs/problem_definition.md).

## Setup

Python 3.12. No API keys.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=src
```

The first run with the encoder downloads `sentence-transformers/all-MiniLM-L6-v2` (about 90 MB).
Set `WILDLIFE_USE_ENCODER=0` to run on rules only. All settings are in [.env.example](.env.example).

## Run

```bash
uvicorn wildlife.app.api:app --app-dir src
```

Open http://127.0.0.1:8000. A new database in `data/` is filled with five synthetic animals.
To start again: `python -m wildlife.domain.seed --reset`.

## Expected input and output

| Role | Input | Output |
|---|---|---|
| Caretaker | We just got an injured barn owl, weighs 310 grams. | Asks for intake date, reason and target weight, then "Succeeded: ... registered as BRD-0007" |
| Caretaker | Is the kestrel ready? | The five checks, each PASS or OPEN with a reason |
| Veterinarian | I clear MAM-0003. | "Succeeded: veterinary clearance recorded" |
| Coordinator | Recommend MAM-0003 for release. | "Pending approval: ..." |
| Veterinarian | Approve it. | "Succeeded: approval recorded" and "Simulated: no physical release" |

Dates in the synthetic data are relative to the day the database was created. Weight readings
older than 7 days fail check C2, so reset the database before a demonstration.

## Tests and evidence

```bash
python -m pytest -q
python -m wildlife.app.transcripts          # evidence/transcripts/
python -m wildlife.nlu.evaluate --data tests/data/nlu_eval.json
```

## Limitations

English only; a fixed species list; one request per message; no authentication (the role is
selected in the page); synthetic thresholds; not yet run on BITS Prayogshala. Each module guide
lists its own limitations.

## Team and AI assistance

Ownership is in [CONTRIBUTIONS.md](CONTRIBUTIONS.md). Claude (Claude Code) was used to draft code,
tests and documentation. Each member must review, run and be able to explain their module.

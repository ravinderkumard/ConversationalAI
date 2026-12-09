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

## Prerequisites

- Python 3.12
- Git
- Internet access for the first installation and the first run (packages, and a model of about 90 MB)
- No API keys or passwords

Run every command below from the repository root.

## Quick start

### Step 1. Get the code

```bash
git clone https://github.com/ravinderkumard/ConversationalAI.git
cd ConversationalAI
```

### Step 2. Create and activate a virtual environment

macOS or Linux:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
```

### Step 3. Install the dependencies

```bash
pip install -r requirements.txt
```

### Step 4. Set the source path

Repeat this in every new terminal.

```bash
export PYTHONPATH=src            # macOS or Linux
```

```powershell
$env:PYTHONPATH = "src"          # Windows PowerShell
```

### Step 5. Start the application

```bash
uvicorn wildlife.app.api:app --app-dir src
```

The first start downloads the language model `sentence-transformers/all-MiniLM-L6-v2`.
Wait until the terminal shows `Application startup complete`.

### Step 6. Check that it is running

Open a second terminal:

```bash
curl http://127.0.0.1:8000/health
```

Expected:

```json
{"status":"ok","service":"ok","database":"ok","encoder":"ok"}
```

### Step 7. Use the chat

Open http://127.0.0.1:8000 in a browser, choose a role and type a message.
On first start, the database `data/wildlife.db` is filled with five synthetic animals.

To stop the application, press `Ctrl+C` in the first terminal.

## Try a release from start to finish

Type these in order in the chat page, changing the role as shown.

| # | Role | Type this | You should see |
|---|---|---|---|
| 1 | Caretaker | Is the kestrel ready? | BRD-0006 is not ready, with each open check and its reason |
| 2 | Veterinarian | I clear MAM-0003. | Succeeded: clearance recorded, all five checks pass |
| 3 | Coordinator | Recommend MAM-0003 for release. | Pending approval |
| 4 | Veterinarian | Approve it. | Succeeded: approval recorded. Simulated: no physical release |

## Reset the data

Stop the application, then run:

```bash
python -m wildlife.domain.seed --reset
```

This deletes what you entered and restores the five synthetic animals. Do this before a
demonstration: dates in the synthetic data are relative to the day the database was created,
and weight readings older than 7 days fail check C2.

## Expected input and output

| Role | Input | Output |
|---|---|---|
| Caretaker | We just got an injured barn owl, weighs 310 grams. | Asks for intake date, reason and target weight, then "Succeeded: ... registered as BRD-0007" |
| Caretaker | Is the kestrel ready? | The five checks, each PASS or OPEN with a reason |
| Veterinarian | I clear MAM-0003. | "Succeeded: veterinary clearance recorded" |
| Coordinator | Recommend MAM-0003 for release. | "Pending approval: ..." |
| Veterinarian | Approve it. | "Succeeded: approval recorded" and "Simulated: no physical release" |

## Tests and evidence

With the virtual environment active and `PYTHONPATH` set:

| What | Command | Output |
|---|---|---|
| All tests | `python -m pytest -q` | All tests pass |
| Use-case and negative-scenario transcripts | `python -m wildlife.app.transcripts` | Files in `evidence/transcripts/` |
| Intent accuracy | `python -m wildlife.nlu.evaluate --data tests/data/nlu_eval.json` | Report in `evidence/nlu/` |

The last two commands overwrite the earlier files in those folders.

## Settings and troubleshooting

All settings are optional environment variables, listed in [.env.example](.env.example).

| Problem | What to do |
|---|---|
| `No module named 'wildlife'` | Set `PYTHONPATH=src` (step 4) and run from the repository root |
| Port 8000 is already in use | Add `--port 8001` to the start command and use that port in the browser |
| The model cannot be downloaded | Start with `WILDLIFE_USE_ENCODER=0 uvicorn wildlife.app.api:app --app-dir src`. Intent handling then uses rules only, and `/health` shows `"encoder":"disabled"`. |
| You want to see each module's output | Set `WILDLIFE_LOG_LEVEL=DEBUG` before starting |

## Limitations

English only; a fixed species list; one request per message; no authentication (the role is
selected in the page); synthetic thresholds; not yet run on BITS Prayogshala. Each module guide
lists its own limitations.

## Team and AI assistance

Ownership is in [CONTRIBUTIONS.md](CONTRIBUTIONS.md). Claude (Claude Code) was used to draft code,
tests and documentation. Each member must review, run and be able to explain their module.

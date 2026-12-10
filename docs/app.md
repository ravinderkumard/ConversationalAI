# Wildlife Rehabilitation Coordinator - Frontend

The frontend is a lightweight chat interface for the Wildlife Rehabilitation
and Release-Readiness Coordinator. It is implemented as one static page at
[`../src/wildlife/app/static/index.html`](../src/wildlife/app/static/index.html) and
served by the FastAPI application. There is no separate frontend build step,
JavaScript package manager, or development server. This is intentional to keep UI simple yet robust.

## Architecture

```text
Browser
  └── GET /                 FastAPI serves static/index.html
      ├── GET /health       Shows backend availability
      ├── POST /chat        Sends a message, role, and session ID
      └── GET /animals/{id} Loads the selected animal and readiness checks
                              │
                              └── FastAPI application pipeline and SQLite
```

The page contains its own HTML, CSS, and vanilla JavaScript. The JavaScript
handles the browser-side session and role selection, conversation rendering,
API requests, animal lookup, and loading/error states. FastAPI owns application
logic and data: chat replies and action statuses come from the backend, while
animal records and readiness results are fetched from its API. The page uses
same-origin relative API URLs, so it should be opened through FastAPI rather
than by opening the HTML file directly.

## Run locally

Use Python 3.12, as referenced by the project dependency notes. From the
repository root:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install fastapi uvicorn
.venv/bin/uvicorn wildlife.app.api:app --app-dir src --reload
```

Then open <http://127.0.0.1:8000/>. The `/docs` endpoint provides the
interactive API documentation.

The encoder is enabled by default and downloads its model the first time it is
used. To start without the encoder (rules-only language understanding), set
`WILDLIFE_USE_ENCODER=0` when launching the server:

```bash
WILDLIFE_USE_ENCODER=0 .venv/bin/uvicorn wildlife.app.api:app --app-dir src --reload
```

The application creates/uses `data/wildlife.db` by default and seeds sample
animals unless configured otherwise. See
[`../src/wildlife/app/pipeline.py`](../src/wildlife/app/pipeline.py) for the database
and seed environment variables.

## Functional UI

- **Role selection:** switch between caretaker, veterinarian, and coordinator;
  the role is sent with each chat request and the interface displays a
  role-specific hint. This is a workflow simulation, not authentication.
- **Conversation:** send a message with the button or Enter; Shift+Enter adds a
  newline. Input is limited to 500 characters, with a live character count.
- **Sample prompts:** the prompt chips fill the message box so they can be
  reviewed or edited before sending.
- **Action feedback:** assistant replies display backend action statuses such
  as succeeded, simulated, pending approval, or failed, alongside status codes.
- **Session controls:** a session ID is kept in browser `sessionStorage`.
  “New session” creates a fresh conversation view and session ID; it does not
  delete records or prior session data from the backend.
- **Animal and readiness panel:** inspect an animal by ID, or use the active
  animal returned by chat. The panel shows identifying details and the C1–C5
  readiness checks, including each check’s result and explanation.
- **Connection and error states:** a banner indicates backend connectivity.
  Failed requests are shown as failures; when a network error occurs, the UI
  explicitly says it cannot confirm whether anything was saved.
- **Responsive layout:** the chat and animal panel sit side by side on wider
  screens and stack on narrower screens.

## Related backend endpoints

| Endpoint | Frontend use |
| --- | --- |
| `GET /health` | Checks service health and controls the connection banner. |
| `POST /chat` | Sends `{session_id, role, message}` and receives the reply, action results, and current animal ID. |
| `GET /animals/{animal_id}` | Loads an animal record and its readiness checks. |

`GET /animals` is also available from the backend API, but the current page
does not call it directly.

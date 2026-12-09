# D2. Architecture and Design

**Course:** AIMLCZG521, Conversational AI. Assignment 1, Phase I
**Group:** 61, Wildlife Rehabilitation and Release-Readiness Coordinator
**Status:** Implemented (8 Dec 2026). Exact interfaces are in [integration.md](integration.md). Not yet run on BITS Prayogshala.
**Requirements:** see [problem_definition.md](problem_definition.md)

## 1. Design principles

1. **Rules decide, language models only interpret.** A model may help to identify what the user wants. It never evaluates a readiness check or writes to the database.
2. **No unearned success.** Replies are built from the result that the backend returns, so a reply cannot report success for an action that failed.
3. **History is added to, not overwritten.** Observations, clearances and decisions are new dated rows.
4. **Everything runs locally.** No paid API or API key is needed.
5. **Ready for Phase II.** Retrieval, analytics and review tools can be added as new modules behind the same interfaces.

## 2. High-level architecture

```mermaid
flowchart LR
    U["Caretaker, veterinarian,<br/>coordinator"] -->|"message + selected role"| UI["1. Web chat page"]
    UI -->|"POST /chat"| API["2. FastAPI service"]
    API --> NLU["3. Language understanding<br/>rules + local encoder"]
    NLU --> DM["4. Dialogue manager<br/>state, context, clarification"]
    DM --> DOM["5. Domain services<br/>records, readiness rules, actions"]
    DOM <--> DB[("6. SQLite")]
    DM <--> DB
    DOM -->|"action results"| RG["7. Response generator<br/>templates"]
    DM -->|"questions"| RG
    RG --> API
    API -->|"reply + status"| UI
```

*Figure 1. High-level architecture.*

| No. | Annotation                                                                        |
| --- | --------------------------------------------------------------------------------- |
| 1   | Shows the conversation, the role selector and a status label on each action reply |
| 2   | Validates requests, runs the pipeline and handles unexpected errors               |
| 3   | Turns text into an intent and entities. It has no database access for writing.    |
| 4   | Decides whether to ask, clarify, decline or act                                   |
| 5   | The only component that changes domain records                                    |
| 6   | Holds animal records, history and conversation state                              |
| 7   | Produces replies from structured results only                                     |

## 3. Component diagram

```mermaid
flowchart TB
    subgraph app["app (Member 4)"]
        routes["api.py"]
        pipeline["pipeline.py"]
        responses["responses.py"]
        web["static/index.html"]
    end
    subgraph nlu["nlu (Member 1)"]
        pre["preprocess.py"]
        rules["intent_rules.py"]
        encoder["intent_encoder.py"]
        entities["entities.py"]
    end
    subgraph dialogue["dialogue (Member 2)"]
        manager["manager.py"]
        state["state.py"]
        resolver["resolver.py"]
    end
    subgraph domain["domain (Member 3)"]
        services["services.py"]
        readiness["readiness.py"]
        repo["repository.py"]
        schema["schema.sql"]
    end
    contracts["contracts.py (shared)"]

    web --> routes --> pipeline
    pipeline --> pre --> rules
    rules --> encoder
    pre --> entities
    pipeline --> manager
    manager --> state
    manager --> resolver
    manager --> services
    services --> readiness
    services --> repo
    state --> repo
    repo --> schema
    pipeline --> responses
    app -.-> contracts
    nlu -.-> contracts
    dialogue -.-> contracts
    domain -.-> contracts
```

*Figure 2. Components and ownership. Solid arrows are calls or use. Dotted arrows show use of the shared data types.*

## 4. User-to-response pipeline

```mermaid
sequenceDiagram
    actor User
    participant API as API and pipeline
    participant NLU
    participant DM as Dialogue manager
    participant DOM as Domain services
    participant DB as SQLite
    participant RG as Response generator

    User->>API: message, role, session ID
    API->>NLU: parse(text)
    NLU-->>API: intent, confidence, entities
    API->>DM: handle(parse result, session, role)
    DM->>DB: load session state
    alt information missing or ambiguous
        DM-->>API: clarification question
    else request complete
        DM->>DOM: execute(command)
        DOM->>DB: transaction
        DB-->>DOM: committed or error
        DOM-->>DM: action results with status
    end
    DM->>DB: save session state
    API->>RG: render(dialogue outcome)
    RG-->>API: reply text
    API-->>User: reply and statuses
```

*Figure 3. One conversational turn.*

| Stage               | What happens                                                                                                                                                   |
| ------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Input preprocessing | Trim and normalise text, reject empty or over-long input, normalise units and animal IDs, keep the original text for the record                                |
| Intent handling     | Apply rules first. If no rule matches, compare the message with example sentences using the local encoder. Below the confidence threshold, return `unknown`. |
| Entity extraction   | Patterns and word lists extract animal ID, species, weight, date, test result and feeding assessment                                                           |
| Context resolution  | Fill "it" or "the owl" from the session, or ask which animal is meant                                                                                          |
| Application logic   | Check the role, validate values, evaluate readiness and run the action                                                                                         |
| State persistence   | Save records in one transaction, then save the session state                                                                                                   |
| Response generation | Fill a template from the dialogue outcome and show the status                                                                                                  |

## 5. Data flows

```mermaid
flowchart LR
    msg["User message"] --> p1(["Parse"])
    ex[("Intent examples")] --> p1
    p1 -->|"intent + entities"| p2(["Manage dialogue"])
    s[("Session state")] <--> p2
    p2 -->|"command"| p3(["Validate and execute"])
    a[("Animals")] <--> p3
    o[("Observations, clearances")] <--> p3
    r[("Recommendations")] <--> p3
    p3 -->|"history entry"| h[("Audit log")]
    p3 -->|"results"| p4(["Render reply"])
    p2 -->|"question"| p4
    p4 --> reply["Reply with status"]
```

*Figure 4. Data flow. Cylinders are stored data and rounded boxes are processing steps.*

## 6. Model and framework selection

### 6.1 Technology decision table

| Area                     | Choice                                                   | Alternatives considered                                                   | Reason                                                              | Trade-off                                  |
| ------------------------ | -------------------------------------------------------- | ------------------------------------------------------------------------- | ------------------------------------------------------------------- | ------------------------------------------ |
| Language                 | Python                                                   | Java, JavaScript                                                          | Required by the course and suited to NLP libraries                  | None significant here                      |
| Service                  | FastAPI with Uvicorn                                     | Flask, Streamlit                                                          | Typed request validation, generated API documentation, easy testing | The chat page has to be written separately |
| Interface                | One static HTML page                                     | Streamlit, command line                                                   | Few dependencies and shows statuses clearly                         | Plain appearance                           |
| Storage                  | SQLite                                                   | JSON files, PostgreSQL                                                    | Transactions without a database server, reproducible from a script  | Limited concurrent writing                 |
| Primary intent handling  | Hand-written rules                                       | Trained classifier, generative model                                      | Predictable and testable, no training data needed                   | Misses unfamiliar phrasing                 |
| Fallback intent handling | `sentence-transformers/all-MiniLM-L6-v2` (provisional) | Small generative model such as `Qwen/Qwen2.5-1.5B-Instruct`, hosted API | Small enough for a CPU, repeatable output, handles paraphrases      | Cannot extract entities or write replies   |
| Entity extraction        | Patterns and word lists                                  | spaCy, generative extraction                                              | The entity set is small and closed                                  | New species need list entries              |
| Dialogue management      | Custom state machine with slot filling                   | Rasa, LangGraph                                                           | Original code that each member can explain                          | Fewer built-in features                    |
| Replies                  | Templates                                                | Generative model                                                          | Status wording stays exact                                          | Replies are repetitive                     |
| Tests                    | pytest with FastAPI test client                          | unittest                                                                  | Short tests and easy parameterisation                               | One more dependency                        |

### 6.2 How the pre-trained encoder works and why it suits this application

The encoder turns a sentence into a 384-number vector, arranged so that sentences with similar meaning lie close together. At startup the application encodes a list of example sentences for each intent. For a message that no rule matches, it encodes the message and picks the intent of the most similar example by cosine similarity. If the best score is below a threshold, the assistant asks the user to rephrase.

It suits this application because the intents are few, no fine-tuning is needed and a new phrasing is supported by adding an example. The threshold will be chosen on a development set. The 60 or more utterances used to measure objective O3 will be kept separate from both the examples and that set.

A message handled by the fallback alone never changes data directly: the assistant first states what it understood and asks for confirmation.

### 6.3 To confirm on BITS Prayogshala

The encoder choice is provisional until the group confirms that Prayogshala can install the libraries and obtain the model, and has enough memory. If it cannot, the system runs on rules only, and the report must say so. Record the model revision, library versions, hardware and threshold for reproducibility.

## 7. Intents

| Intent                                    | Required information                                          | Allowed roles             | Changes data            |
| ----------------------------------------- | ------------------------------------------------------------- | ------------------------- | ----------------------- |
| `register_intake`                       | species, intake date, intake weight, reason, target weight    | Caretaker, veterinarian   | Yes                     |
| `record_observation`                    | animal, and a weight, test result, feeding assessment or note | Caretaker, veterinarian   | Yes                     |
| `check_readiness`                       | animal                                                        | All                       | No                      |
| `show_history`                          | animal                                                        | All                       | No                      |
| `list_animals`                          | none                                                          | All                       | No                      |
| `grant_clearance`, `refuse_clearance` | animal                                                        | Veterinarian              | Yes                     |
| `request_release`                       | animal                                                        | Coordinator, veterinarian | Yes, if all checks pass |
| `approve_release`, `reject_release`   | pending recommendation                                        | Veterinarian              | Yes                     |
| `confirm`, `deny`, `cancel`         | an open question                                              | All                       | Depends on the question |
| `help`, `out_of_scope`, `unknown`   | none                                                          | All                       | No                      |

## 8. Dialogue state and context design

### 8.1 Session state

| Field                 | Purpose                                                  |
| --------------------- | -------------------------------------------------------- |
| `session_id`        | Identifies the conversation                              |
| `current_animal_id` | The animal that "it" refers to                           |
| `pending_intent`    | A request that is waiting for more information           |
| `slots`             | Values already collected for that request                |
| `awaiting`          | The slot, choice or confirmation that was last asked for |
| `candidates`        | Animals offered in a clarification question              |
| `failed_attempts`   | Count of replies that did not answer the question        |

State is saved in SQLite as JSON after every turn, so it survives a restart.

### 8.2 State diagram

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Collecting: required value missing
    Idle --> Disambiguating: several possible animals
    Idle --> Confirming: intent came from fallback
    Idle --> Executing: request complete
    Collecting --> Collecting: values still missing
    Collecting --> Executing: all values present
    Collecting --> Idle: cancel
    Disambiguating --> Collecting: animal chosen, values missing
    Disambiguating --> Executing: animal chosen, request complete
    Disambiguating --> Idle: cancel
    Confirming --> Collecting: confirmed, values missing
    Confirming --> Executing: confirmed, request complete
    Confirming --> Idle: denied
    Executing --> Idle: results returned
```

*Figure 5. Dialogue states.*

### 8.3 Context rules

1. An animal named in the current message replaces `current_animal_id`.
2. A species word such as "the turtle" selects the matching animal if exactly one is registered, and otherwise starts a clarification.
3. "It" refers to `current_animal_id`. If that is empty, ask which animal.
4. A value already held in `slots` is not asked for again.
5. A new request during collection abandons the pending one, and the reply says so.
6. After two replies that do not answer a question, show an example and offer to cancel.
7. Changing the role keeps `current_animal_id` and discards any pending request.

## 9. Data model and persistence

```mermaid
erDiagram
    ANIMAL ||--o{ OBSERVATION : has
    ANIMAL ||--o{ CLEARANCE : receives
    ANIMAL ||--o{ RECOMMENDATION : has
    ANIMAL ||--o{ AUDIT_LOG : traced_by
    ANIMAL {
        text animal_id PK
        text species
        text animal_group
        date intake_date
        real intake_weight_g
        real target_weight_g
        text rescue_reason
    }
    OBSERVATION {
        int id PK
        text animal_id FK
        int event_seq
        date observed_on
        text kind
        text value
        bool adverse
        text recorded_by_role
    }
    CLEARANCE {
        int id PK
        text animal_id FK
        int event_seq
        text decision
        text recorded_by_role
        datetime created_at
    }
    RECOMMENDATION {
        int id PK
        text animal_id FK
        text state
        datetime created_at
        datetime decided_at
    }
    AUDIT_LOG {
        int id PK
        text animal_id FK
        text action
        text status
        text detail
        datetime created_at
    }
```

*Figure 6. Data model. Session state is held in a separate `session` table keyed by `session_id`.*

- Animal IDs use the prefixes `BRD`, `MAM` and `TRT` with a four-digit number.
- `event_seq` is one increasing number shared by observations and clearances, so the order of records is unambiguous even on the same date.
- The latest weight, movement test and feeding assessment are chosen by observation date, then `event_seq`.
- A clearance stops being valid when a later record has `adverse` set: a failed movement test, feeding that is not independent, a weight below target, or a note the user marks as a setback.
- Release status is not stored on the animal. It is read from its recommendations.

### Recommendation states

```mermaid
stateDiagram-v2
    [*] --> PendingApproval: all five checks pass
    PendingApproval --> Approved: veterinarian approves, checks still pass
    PendingApproval --> Rejected: veterinarian rejects
    PendingApproval --> Withdrawn: a check no longer passes
    Approved --> [*]
    Rejected --> [*]
    Withdrawn --> [*]
```

*Figure 7. Recommendation life cycle.*

Readiness is evaluated again at the moment of approval, because a weight reading may have become older than 7 days.

## 10. Module interfaces

These signatures are the contract between members. Change them only by group agreement.

Added during implementation (the types below are unchanged): `Animal`, `CheckResult`, `Readiness`,
`HistoryEntry`, `TurnResult`, the `DomainPort` and `SessionBackend` protocols, two exceptions and the
role table. `handle` also accepts `today`. `GET /animals` lists the animals. A turtle must pass both
swimming and mobility for C3. See [integration.md](integration.md).

### 10.1 Shared types (`contracts.py`)

```python
from dataclasses import dataclass, field
from enum import Enum


class Role(str, Enum):
    CARETAKER = "caretaker"
    VETERINARIAN = "veterinarian"
    COORDINATOR = "coordinator"


class ActionStatus(str, Enum):
    SUCCEEDED = "succeeded"
    SIMULATED = "simulated"
    FAILED = "failed"
    PENDING_APPROVAL = "pending_approval"


@dataclass
class ParseResult:
    text: str
    intent: str
    confidence: float
    source: str                      # "rule", "encoder" or "none"
    entities: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


@dataclass
class Command:
    intent: str
    role: Role
    slots: dict


@dataclass
class ActionResult:
    status: ActionStatus
    code: str                        # e.g. "release_blocked"
    data: dict = field(default_factory=dict)


@dataclass
class DialogueOutcome:
    kind: str                        # "ask", "confirm", "result", "info", "decline"
    code: str                        # selects the reply template
    data: dict = field(default_factory=dict)
    results: list[ActionResult] = field(default_factory=list)
```

### 10.2 Module functions

| Module    | Function                                                    | Returns                                                        | Behaviour on error                                              |
| --------- | ----------------------------------------------------------- | -------------------------------------------------------------- | --------------------------------------------------------------- |
| NLU       | `parse(text: str, today: date)`                           | `ParseResult`                                                | Fills `errors`; falls back to rules only if the encoder fails |
| Dialogue  | `handle(parse: ParseResult, session_id: str, role: Role)` | `DialogueOutcome`                                            | Asks or declines; does not guess                                |
| Domain    | `execute(command: Command, today: date)`                  | `list[ActionResult]`                                         | Returns `FAILED` after rolling back                           |
| Domain    | `evaluate_readiness(animal_id: str, today: date)`         | Result of checks C1 to C5, each with pass or fail and a reason | Raises `UnknownAnimal`                                        |
| Domain    | `find_animals(species: str \| None, group: str \| None)`    | List of animals                                                | Raises `StorageUnavailable`                                   |
| Responses | `render(outcome: DialogueOutcome)`                        | Reply string                                                   | Uses a safe general message for an unknown code                 |

Passing `today` in makes date-dependent tests repeatable.

Read-only requests return no `ActionResult`; their data is carried in `DialogueOutcome.data`. An approval returns two results: `SUCCEEDED` for the recorded decision and `SIMULATED` for the physical release.

### 10.3 HTTP interface

| Method and path              | Request                                                          | Response                                                                                                   |
| ---------------------------- | ---------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| `POST /chat`               | `{"session_id": "...", "role": "caretaker", "message": "..."}` | `{"reply": "...", "results": [{"status": "succeeded", "code": "..."}], "current_animal_id": "BRD-0007"}` |
| `GET /animals/{animal_id}` | none                                                             | Animal record and readiness, or 404                                                                        |
| `GET /health`              | none                                                             | Service, database and encoder availability                                                                 |

## 11. Error handling

| Failure                          | Handling                                                         | Scenario  |
| -------------------------------- | ---------------------------------------------------------------- | --------- |
| Unknown animal                   | Say so and offer to list or register                             | N1        |
| Invalid weight or date           | Reject, save nothing, ask again                                  | N2        |
| Ambiguous animal                 | List the candidates and ask                                      | N3        |
| Treatment or medication question | Decline and direct to a veterinarian                             | N4        |
| Database cannot be written       | Roll back, return `FAILED`, keep the service running           | N5        |
| Setback after clearance          | Save it, invalidate clearance, withdraw a pending recommendation | N6        |
| Role not permitted               | Return `FAILED` with the permitted role                        | UC5       |
| Encoder unavailable              | Continue with rules and report it in `/health`                 | Edge case |
| Unexpected exception             | Log it, return a general failure reply and never a success       | Edge case |

## 12. Source layout

```text
src/wildlife/
    contracts.py
    nlu/        preprocess.py  intent_rules.py  intent_encoder.py  entities.py
    dialogue/   manager.py  state.py  resolver.py
    domain/     services.py  readiness.py  repository.py  schema.sql  seed.py
    app/        api.py  pipeline.py  responses.py  static/index.html
tests/
```

## 13. Phase II extension points

| Extension                                  | Where it attaches                                        |
| ------------------------------------------ | -------------------------------------------------------- |
| Species-guideline retrieval with citations | New `retrieval` module called by the dialogue manager  |
| Milestone analytics                        | New read-only service over observations                  |
| Veterinary review workflow                 | More recommendation states and review records            |
| Release approval tools and audit trail     | New domain actions that return the same `ActionResult` |

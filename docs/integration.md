# Integration points between the modules

Every value that crosses a module boundary is a type from `src/wildlife/contracts.py`.
Change that file only by group agreement.

## 1. One turn

```mermaid
flowchart LR
    UI["Web page"] -->|"I1 POST /chat JSON"| API["app/api.py"]
    API -->|"I2 session_id, role, message"| P["app/pipeline.py"]
    P -->|"I3 text, today"| NLU["nlu"]
    NLU -->|"ParseResult"| P
    P -->|"I4 ParseResult, session_id, role, today"| DM["dialogue"]
    DM -->|"I5 Command and queries"| DOM["domain"]
    DOM -->|"ActionResult list, records"| DM
    DM -->|"I6 load and save state"| REPO["domain/repository.py"]
    DM -->|"DialogueOutcome"| P
    P -->|"I7 DialogueOutcome"| RG["app/responses.py"]
    RG -->|"reply text"| P
```

| # | From → to | Owner of each side | Call | Input | Output | On error |
|---|---|---|---|---|---|---|
| I1 | Page → API | 4 → 4 | `POST /chat` | `{session_id, role, message}` | `{reply, results[{status, code}], current_animal_id}` | 422 for a bad request; a `failed` reply for an unexpected error |
| I2 | API → pipeline | 4 → 4 | `Pipeline.run_turn(session_id, role, message, today=None)` | strings and `Role` | `TurnResult` | Raises; the API converts it |
| I3 | Pipeline → NLU | 4 → 1 | `Parser.parse(text, today)` | raw text, `date` | `ParseResult` | Never raises; fills `errors` |
| I4 | Pipeline → dialogue | 4 → 2 | `DialogueManager.handle(parse, session_id, role, today=None)` | `ParseResult`, `str`, `Role`, `date` | `DialogueOutcome` | Never guesses; storage errors become a `FAILED` result |
| I5 | Dialogue → domain | 2 → 3 | `DomainPort` (section 3) | `Command`, IDs | `list[ActionResult]`, records | `execute` never raises for bad data or storage; queries raise `UnknownAnimal`, `StorageUnavailable` |
| I6 | Dialogue → repository | 2 → 3 | `SessionBackend.load_session`, `save_session` | session ID, JSON string | JSON string or `None` | `StorageUnavailable`; state is then held in memory |
| I7 | Pipeline → responses | 4 → 4 | `render(outcome)` | `DialogueOutcome` | reply string | Safe general message |

The only place where concrete classes are connected is `build_app_context()` in
`app/pipeline.py`. The dialogue module imports no domain code: it sees only `DomainPort`
and `SessionBackend`.

## 2. NLU output: `ParseResult`

| Field | Meaning |
|---|---|
| `text` | Cleaned message with the original capitals |
| `intent` | One of the intents in architecture section 7, or `unknown` |
| `confidence` | 1.0 for a rule, 0.8 for an intent inferred from data, the similarity for the encoder |
| `source` | `rule`, `encoder` or `none` |
| `entities` | See [nlu.md](nlu.md), "Entities returned" |
| `errors` | `empty_input`, `too_long`, `invalid_type`, `invalid_date`, `multiple_weights`, `encoder_unavailable` |

What dialogue relies on: `source="encoder"` is confirmed before data changes, and
`confidence < 1` on `record_observation` may be the answer to an open question.

## 3. Domain interface: `DomainPort`

| Method | Returns |
|---|---|
| `execute(command, today)` | `list[ActionResult]` |
| `evaluate_readiness(animal_id, today)` | `Readiness` (five `CheckResult`: `id, name, passed, reason`) |
| `find_animals(species=None, group=None)` | `list[Animal]` |
| `get_animal(animal_id)` | `Animal` |
| `get_history(animal_id)` | `list[HistoryEntry]` |
| `latest_weight(animal_id)` | grams or `None` |
| `recommendation_state(animal_id)` | `pending_approval`, `approved`, `rejected`, `withdrawn` or `None` |
| `pending_recommendations()` | animal IDs |
| `validate_value(field, value, today)` | error code or `None` |

### `Command.slots` by intent

| Intent | Slots |
|---|---|
| `register_intake` | `species`, `animal_group`, `intake_date`, `intake_weight_g`, `rescue_reason`, `target_weight_g` (all required) |
| `record_observation` | `animal_id`; at least one of `weight_g`, `test_result` (with optional `test_kind`), `feeding`, `note` (with optional `adverse`); optional `observed_on` |
| `grant_clearance`, `refuse_clearance`, `request_release`, `approve_release`, `reject_release` | `animal_id` |

Dates are ISO strings, weights are grams, groups are `bird`, `mammal`, `turtle`.

### `ActionResult` codes

| Status | Codes |
|---|---|
| `succeeded` | `intake_registered`, `weight_recorded`, `test_recorded`, `feeding_recorded`, `note_recorded`, `clearance_recorded`, `clearance_refused`, `clearance_invalidated`, `recommendation_withdrawn`, `approval_recorded`, `rejection_recorded` |
| `pending_approval` | `recommendation_created` |
| `simulated` | `release_simulated` |
| `failed` | `release_blocked`, `approval_blocked`, `recommendation_already_pending`, `no_pending_recommendation`, `already_released`, `role_not_permitted`, `unknown_animal`, `invalid_weight`, `invalid_date`, `invalid_value`, `invalid_group`, `missing_field`, `test_not_applicable`, `storage_unavailable`, `unsupported_action`, `internal_error` |

## 4. Dialogue output: `DialogueOutcome`

| `kind` | `code` | Main `data` keys |
|---|---|---|
| `ask` | `ask_animal` | `candidates`, `unknown` |
| `ask` | `ask_slot` | `slot`, `missing`, `weights`, `problem` |
| `ask` | `ask_observation` | `animal_id`, `expect` |
| `confirm` | `confirm_intent`, `confirm_animal` | `intent`, `animal`, `values` |
| `result` | `action_result` | `intent`; the results are in `outcome.results` |
| `info` | `readiness` | `animal`, `ready`, `checks`, `recommendation_state` |
| `info` | `history` / `animals` | `animal`, `entries` / `animals` |
| `info` | `help`, `what_next`, `not_understood`, `unknown_animal`, `cancelled`, `nothing_to_cancel`, `nothing_to_confirm`, `nothing_pending`, `empty_input`, `too_long`, `invalid_type` | as needed |
| `decline` | `out_of_scope` | |

Every outcome also carries `data["current_animal_id"]`. It may carry `abandoned`,
`still_pending`, `repeat` and `offer_help`, which add a sentence to the reply.
A question can carry a `FAILED` result, for example when a negative weight is rejected.

## 5. Worked example

Message: `MAM-0003 failed today's mobility test.` (caretaker, after clearance and a pending recommendation)

| Step | Value |
|---|---|
| `ParseResult` | `record_observation`, rule, `{animal_id: MAM-0003, date, test_kind: mobility, test_result: fail}` |
| `Command` | `record_observation`, `{animal_id, observed_on, test_kind, test_result}` |
| `ActionResult`s | `succeeded test_recorded`, `succeeded clearance_invalidated`, `succeeded recommendation_withdrawn` |
| `DialogueOutcome` | `result / action_result` |
| Reply | three lines, each starting "Succeeded:" |

To see this for every scenario: `python -m wildlife.app.transcripts --trace`.

## 6. Other HTTP endpoints

| Path | Response |
|---|---|
| `GET /` | The chat page |
| `GET /health` | `{status, service, database: ok/read_only/unavailable, encoder: ok/disabled/unavailable}` |
| `GET /animals` | List of `Animal` |
| `GET /animals/{id}` | `Animal` plus `latest_weight_g`, `recommendation_state`, `readiness`; 404 or 503 |

# Dialogue module (Member 2): state, context and clarification

**Design:** architecture.md, section 8. **Interfaces:** [integration.md](integration.md), I4 to I6.

## What it does

`DialogueManager.handle(parse, session_id, role, today) -> DialogueOutcome` decides whether to
ask, confirm, decline or act. It writes no reply text and changes no records itself.

| File | Responsibility |
|---|---|
| `dialogue/manager.py` | State machine: routing, slot filling, confirmation, execution |
| `dialogue/state.py` | `SessionState` (what is remembered) and `SessionStore` (persistence) |
| `dialogue/resolver.py` | Which animal is meant: ID, species word, "it", or a choice from a list |
| `tests/dialogue/` | Multi-turn tests |

## Key design points

- **Order of questions for an intake:** species, intake weight, intake date, reason, target weight. Known values are skipped.
- **Answer or new request?** `_is_new_request` decides. "weight is 420 g" during an intake is an answer; "Is MAM-0003 ready?" abandons the intake and the reply says so.
- **Species words never guess:** "the turtle" with two turtles lists both.
- **Encoder results are confirmed** before any data change, and the encoder can never supply the "yes".
- **Roles are checked before questions are asked**, so nobody answers five questions and is then refused.
- **State survives a restart** (SQLite). If it cannot be saved it is kept in memory.

## Run and demonstrate

```bash
python -m pytest tests/dialogue -v
python -m wildlife.app.transcripts --trace     # see evidence/transcripts/N3.md, UC1.md, UC2.md
```

## A technical problem worth explaining

A follow-up such as "weight is 420 g" is classified by the NLU as `record_observation`, the same
as a new request. Treating it as new would abandon the intake. The manager uses the NLU
confidence (0.8 means inferred from data only) and whether a different animal is named.

## Limitations

- One open request per session; a second one replaces it.
- A free-text question (reason, note) accepts almost any sentence, including "I do not know".
- "Check the second one" works only as an answer to a question, not after a plain list.

# Domain module (Member 3): records, readiness rules and actions

**Design:** architecture.md, section 9; problem_definition.md, sections 6 and 7.
**Interfaces:** [integration.md](integration.md), I5 and I6.

## What it does

The only code that changes animal records. `DomainService` implements `DomainPort`.

| File | Responsibility |
|---|---|
| `domain/schema.sql` | Tables; a unique index allows one pending recommendation per animal |
| `domain/repository.py` | All SQL; one transaction per action; database errors become `StorageUnavailable` |
| `domain/readiness.py` | Checks C1 to C5 as a pure function |
| `domain/services.py` | Role checks, validation, actions, audit log |
| `domain/seed.py` | Synthetic data |
| `tests/domain/` | Rule boundaries, statuses, rollback |

## Key design points

- **Nothing is overwritten.** Observations, clearances and recommendations are dated rows.
- **Results are returned only after the commit**, so success cannot be reported for a rolled-back change.
- **All or nothing:** one invalid value means no value from that message is saved.
- **Clearance is not a flag.** C5 compares sequence numbers: any adverse record after the clearance cancels it.
- **Approval evaluates readiness again**, because a weight reading may be more than 7 days old by then.
- **Turtles need both swimming and mobility.** A pass in only one does not meet C3. A "movement" or unnamed test counts as the group's own test.
- **The intake weight is also the first weight reading.**
- Weights must be above 0 and at most 500 kg; dates cannot be in the future or before intake.

## Run and demonstrate

```bash
python -m pytest tests/domain -v
python -m wildlife.domain.seed --reset           # creates data/wildlife.db
sqlite3 data/wildlife.db 'SELECT * FROM audit_log ORDER BY id DESC LIMIT 10'
WILDLIFE_DB_READONLY=1 uvicorn wildlife.app.api:app --app-dir src   # scenario N5
```

## A technical problem worth explaining

Two records on the same day have no order by date alone, so "failed after clearance" could not
be decided. Observations and clearances share one increasing `event_seq`.

## Limitations

- Thresholds are synthetic, not veterinary guidance.
- SQLite allows one writer at a time.
- Records cannot be corrected in place; a newer entry supersedes an older one.
- Roles are chosen by the user; there is no authentication.

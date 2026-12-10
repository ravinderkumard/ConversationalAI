# UC5: Record veterinary clearance

Run at 2026-12-10T23:43:39, Python 3.14.1, Windows AMD64.
Encoder: not used.
All data is synthetic.

**Turn 1, caretaker:** I clear MAM-0003 for release.

```text
Failed: the caretaker role cannot record veterinary clearance. Permitted: veterinarian. Nothing was changed.
```
Action statuses: failed:role_not_permitted

```text
NLU      intent=grant_clearance source=rule entities={'animal_id': 'MAM-0003'}
Dialogue kind=result code=action_result
Domain   failed role_not_permitted {'role': 'caretaker', 'intent': 'grant_clearance', 'allowed': ['veterinarian']}
```

**Turn 2, veterinarian:** I clear MAM-0003 for release.

```text
Succeeded: veterinary clearance recorded for MAM-0003. All five checks now pass.
```
Action statuses: succeeded:clearance_recorded

```text
NLU      intent=grant_clearance source=rule entities={'animal_id': 'MAM-0003'}
Dialogue kind=result code=action_result
Domain   succeeded clearance_recorded {'animal_id': 'MAM-0003', 'open_checks': []}
```

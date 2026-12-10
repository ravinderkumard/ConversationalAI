# UC4: Block an early release

Run at 2026-12-10T23:43:39, Python 3.14.1, Windows AMD64.
Encoder: not used.
All data is synthetic.

**Turn 1, caretaker:** We just got an injured barn owl, weighs 310 grams.

```text
I still need: intake date, reason for rescue, target weight. On what date was it admitted? (for example "today" or "3 December")
```
Action statuses: no action

```text
NLU      intent=register_intake source=rule entities={'unit_assumed': True, 'weight_g': 310.0, 'species': 'barn owl', 'animal_group': 'bird'}
Dialogue kind=ask code=ask_slot
```

**Turn 2, caretaker:** 20 days ago

```text
I still need: reason for rescue, target weight. Why was it rescued?
```
Action statuses: no action

```text
NLU      intent=unknown source=none entities={'date': '2026-11-20'}
Dialogue kind=ask code=ask_slot
```

**Turn 3, caretaker:** hit by a car

```text
What is its target release weight, in grams?
```
Action statuses: no action

```text
NLU      intent=unknown source=none entities={}
Dialogue kind=ask code=ask_slot
```

**Turn 4, caretaker:** 420 g

```text
Succeeded: barn owl registered as BRD-0007. Intake 2026-11-20, weight 310 g, target 420 g.
```
Action statuses: succeeded:intake_registered

```text
NLU      intent=unknown source=none entities={'weight_g': 420.0}
Dialogue kind=result code=action_result
Domain   succeeded intake_registered {'animal_id': 'BRD-0007', 'species': 'barn owl', 'intake_date': '2026-11-20', 'intake_weight_g': 310.0, 'target_weight_g': 420.0}
```

**Turn 5, caretaker:** Update BRD-0007, weight is 365 g today.

```text
Succeeded: weight 365.0 g recorded for BRD-0007 (2026-12-10).
```
Action statuses: succeeded:weight_recorded

```text
NLU      intent=record_observation source=rule entities={'animal_id': 'BRD-0007', 'date': '2026-12-10', 'weight_g': 365.0}
Dialogue kind=result code=action_result
Domain   succeeded weight_recorded {'value': 365.0, 'animal_id': 'BRD-0007', 'observed_on': '2026-12-10'}
```

**Turn 6, caretaker:** It also passed the flight test.

```text
Succeeded: flight test 'pass' recorded for BRD-0007 (2026-12-10).
```
Action statuses: succeeded:test_recorded

```text
NLU      intent=record_observation source=rule entities={'test_kind': 'flight', 'test_result': 'pass', 'refers_to_current': True}
Dialogue kind=result code=action_result
Domain   succeeded test_recorded {'kind': 'flight', 'value': 'pass', 'animal_id': 'BRD-0007', 'observed_on': '2026-12-10'}
```

**Turn 7, coordinator:** Recommend BRD-0007 for release, we need the cage.

```text
Failed: release recommendation blocked for BRD-0007. Open checks: Target weight (latest weight 365 g of 420 g target, 0 days old); Independent feeding (no feeding assessment recorded); Veterinary clearance (no valid veterinary clearance). No recommendation was created.
```
Action statuses: failed:release_blocked

```text
NLU      intent=request_release source=rule entities={'animal_id': 'BRD-0007'}
Dialogue kind=result code=action_result
Domain   failed release_blocked {'animal_id': 'BRD-0007', 'open_checks': [{'name': 'Target weight', 'reason': 'latest weight 365 g of 420 g target, 0 days old'}, {'name': 'Independent feeding', 'reason': 'no feeding assessment recorded'}, {'name': 'Veterinary clearance', 'reason': 'no valid veterinary clearance'}]}
```

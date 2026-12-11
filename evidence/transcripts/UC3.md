# UC3: Ask about readiness

Run at 2026-12-11T09:55:23, Python 3.12.14, Windows AMD64.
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
NLU      intent=unknown source=none entities={'date': '2026-11-21'}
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
Succeeded: barn owl registered as BRD-0007. Intake 2026-11-21, weight 310 g, target 420 g.
```
Action statuses: succeeded:intake_registered

```text
NLU      intent=unknown source=none entities={'weight_g': 420.0}
Dialogue kind=result code=action_result
Domain   succeeded intake_registered {'animal_id': 'BRD-0007', 'species': 'barn owl', 'intake_date': '2026-11-21', 'intake_weight_g': 310.0, 'target_weight_g': 420.0}
```

**Turn 5, caretaker:** Update BRD-0007, weight is 365 g today.

```text
Succeeded: weight 365 g recorded for BRD-0007 (2026-12-11).
```
Action statuses: succeeded:weight_recorded

```text
NLU      intent=record_observation source=rule entities={'animal_id': 'BRD-0007', 'date': '2026-12-11', 'weight_g': 365.0}
Dialogue kind=result code=action_result
Domain   succeeded weight_recorded {'animal_id': 'BRD-0007', 'kind': 'weight', 'value': '365', 'observed_on': '2026-12-11'}
```

**Turn 6, caretaker:** It also passed the flight test.

```text
Succeeded: flight test 'pass' recorded for BRD-0007 (2026-12-11).
```
Action statuses: succeeded:test_recorded

```text
NLU      intent=record_observation source=rule entities={'test_kind': 'flight', 'test_result': 'pass', 'refers_to_current': True}
Dialogue kind=result code=action_result
Domain   succeeded test_recorded {'animal_id': 'BRD-0007', 'kind': 'flight', 'value': 'pass', 'observed_on': '2026-12-11'}
```

**Turn 7, caretaker:** Is the owl ready to go?

```text
BRD-0007 (barn owl) is not ready.
PASS  C1 Quarantine complete: 20 of 14 days
OPEN  C2 Target weight: 365 g of 420 g
PASS  C3 Flight test: latest result is pass
OPEN  C4 Independent feeding: no assessment
OPEN  C5 Veterinary clearance: not granted
```
Action statuses: no action

```text
NLU      intent=check_readiness source=rule entities={'species': 'owl', 'animal_group': 'bird'}
Dialogue kind=info code=readiness
```

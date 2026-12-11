# UC1: Register an intake with missing details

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

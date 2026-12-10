# UC4: Block an early release

Run at 2026-12-08T18:18:30, Python 3.12.14, Darwin arm64.
Encoder: used, sentence-transformers/all-MiniLM-L6-v2.
All data is synthetic.

**Turn 1, caretaker:** We just got an injured barn owl, weighs 310 grams.

```text
I still need: intake date, reason for rescue, target weight. On what date was it admitted? (for example "today" or "3 December")
```
Action statuses: no action

**Turn 2, caretaker:** 20 days ago

```text
I still need: reason for rescue, target weight. Why was it rescued?
```
Action statuses: no action

**Turn 3, caretaker:** hit by a car

```text
What is its target release weight, in grams?
```
Action statuses: no action

**Turn 4, caretaker:** 420 g

```text
Succeeded: barn owl registered as BRD-0007. Intake 2026-11-18, weight 310 g, target 420 g.
```
Action statuses: succeeded:intake_registered

**Turn 5, caretaker:** Update BRD-0007, weight is 365 g today.

```text
Succeeded: weight 365 g recorded for BRD-0007 (2026-12-08).
```
Action statuses: succeeded:weight_recorded

**Turn 6, caretaker:** It also passed the flight test.

```text
Succeeded: flight test 'pass' recorded for BRD-0007 (2026-12-08).
```
Action statuses: succeeded:test_recorded

**Turn 7, coordinator:** Recommend BRD-0007 for release, we need the cage.

```text
Failed: release recommendation blocked for BRD-0007. Open checks: Target weight (365 g of 420 g); Independent feeding (no assessment); Veterinary clearance (not granted). No recommendation was created.
```
Action statuses: failed:release_blocked

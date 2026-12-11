# D4. Initial Tests, Results and Limitations

**Course:** AIMLCZG521, Conversational AI. Assignment 1, Phase I
**Group:** 61, Wildlife Rehabilitation and Release-Readiness Coordinator
**Last run:** 11 Dec 2026, Windows 11, Python 3.12.14 (see section 6 to reproduce)

## 1. Test approach

| Level | What it checks | Where | Count |
|---|---|---|---|
| Unit: NLU | Preprocessing, entities, intent rules, encoder fallback, labelled datasets | `tests/nlu/` | 98 |
| Unit: domain | The five readiness rules (pure function), actions, roles, validation, transactions | `tests/domain/` | 32 |
| Unit: replies | The status word always matches the backend status (O2) | `tests/app/test_responses.py` | 101 |
| API | `POST /chat`, `GET /animals`, `/health`, invalid requests, unexpected errors | `tests/app/test_api.py` | 7 |
| Scenario (end to end) | Every use case, negative scenario and conversational-quality check, turn by turn through the full pipeline on a fresh synthetic database | `tests/scenarios/test_scenarios.py` | 21 |
| **Total** | | `python -m pytest` | **259, all pass** |

The scenario tests call `Pipeline.run_turn`, the same function behind `POST /chat`. Each test checks the reply text, the action statuses **and** the stored records, so a reply cannot pass by wording alone. Objectives O1 to O6 are measured separately by `python -m wildlife.app.metrics` (section 5).

## 2. Scenario test table (expected vs actual)

S = succeeded, P = pending approval, F = failed, M = simulated. "Actual" is the output of the last run. The full replies are in `evidence/transcripts/`.

| Test | Scenario | Input (role) | Expected | Actual | Result |
|---|---|---|---|---|---|
| T01 | UC1 intake with missing details | C: "We just got an injured barn owl, weighs 310 grams." → "20 days ago" → "hit by a car" → "420 g" | Asks only for date, reason and target, in that order; never asks species or weight again; saves once complete | "I still need: intake date, reason for rescue, target weight…" … "Succeeded: barn owl registered as BRD-0007. Intake 2026-11-21, weight 310 g, target 420 g." DB row correct | Pass |
| T02 | UC2 observations across turns (**multi-turn context**) | C: "Update BRD-0007, weight is 365 g today." → "It also passed the flight test." | "it" resolves to BRD-0007; both records attached to it; ID not asked | S weight_recorded, then S test_recorded for BRD-0007; no "Which animal" | Pass |
| T03 | UC3 readiness | C: "Is the owl ready to go?" | Owl found from context; all five checks with reasons | "BRD-0007 (barn owl) is not ready." C1 PASS 20 of 14 days, C2 OPEN 365 g of 420 g, C3 PASS, C4 OPEN no assessment, C5 OPEN not granted | Pass |
| T04 | UC4 early release blocked | K: "Recommend BRD-0007 for release, we need the cage." | F release_blocked, open checks listed, no recommendation stored | "Failed: release recommendation blocked for BRD-0007. Open checks: …" `recommendation_state` = none | Pass |
| T05 | UC5 clearance needs the vet role | C then V: "I clear MAM-0003 for release." | Caretaker: F with reason; vet: S | F role_not_permitted "Nothing was changed"; then S clearance_recorded "All five checks now pass" | Pass |
| T06 | UC6 recommend and approve | V: "I clear MAM-0003." K: "Recommend MAM-0003 for release." V: "Approve it." | P, then S approval + M release (simulated, not real) | P recommendation_created; S approval_recorded + M release_simulated; state = approved | Pass |
| T07 | N1 unknown animal | C: "Show status of BRD-9999." | Says it does not exist; offers alternatives; no action | "I have no record of BRD-9999. You can say \"list animals\" or register a new intake."; no action | Pass |
| T08 | N2 invalid value, then correction | C: "BRD-0006 weighs -20 g." → "190 g" | F, nothing saved, asks again; then S without asking for the animal again | F invalid_weight, weight unchanged; then S weight_recorded 190 g | Pass |
| T09 | N3 ambiguous reference | C: "Add a note for the turtle." → "the second one" → "Basking and alert this morning" | Lists both turtles and asks; note saved to the chosen one | Asked with TRT-0001 and TRT-0002; note saved to TRT-0002 only | Pass |
| T10 | N4 out of scope | C: "What antibiotic dose should I give it?" | Declines treatment advice, points to a veterinarian | Declined; no action | Pass |
| T11 | N5 database cannot be written (**graceful recovery**) | C: "BRD-0006 weighs 190 g." with a read-only DB | F storage_unavailable; "Nothing was saved"; service keeps running and can still read | F storage_unavailable; history still shown; weight unchanged at 185 g | Pass |
| T12 | N6 setback after clearance | Clear, recommend, then C: "MAM-0003 failed today's mobility test." then V: "Approve it." | Result saved; clearance invalidated; pending recommendation withdrawn; approval then fails | S test_recorded, S clearance_invalidated, S recommendation_withdrawn; F no_pending_recommendation | Pass |

T07 to T12 are the negative and edge-input tests. T11 also shows that the backend status is reported honestly when an operation fails.

## 3. Conversational quality

| Test | Quality criterion (brief, D4) | Input | Expected | Actual | Result |
|---|---|---|---|---|---|
| Q1 | Avoids asking for information already supplied | "Register a hedgehog, 300 g, admitted yesterday, target 450 g" | Asks only "Why was it rescued?" | Exactly that question; then saved as MAM-0004. With all five values in one message, it saves at once | Pass |
| Q2 | Retains context across an unrelated question | Mid-intake: "What antibiotic dose should I give it?" | Declines, then reminds that the intake is still open | Declined + "We were about to register a new intake…"; intake later completed | Pass |
| Q3 | Responds appropriately when the user abandons | "cancel" during an intake | Cancelled, nothing saved | "Cancelled: I will not register a new intake. Nothing was changed."; still 5 animals | Pass |
| Q4 | Says what happened to an unfinished request | "list birds" during an intake | Lists birds and says the intake was dropped and not saved | "(I dropped the unfinished request… Nothing was saved for it.)" | Pass |
| Q5 | Context survives a change of role | C: "Is MAM-0003 ready?" then V: "I clear it." | "it" = MAM-0003 | S clearance_recorded for MAM-0003 | Pass |
| Q6 | Clarifies before acting on an inferred target | V in a new session: "Approve it." (one pending) | Names the animal and asks for confirmation; acts only after "yes" | Asked about MAM-0003; S approval_recorded after "yes" | Pass |
| Q7 | Helps after repeated non-answers | "Update BRD-0006", "hmm", "hmm" | Repeats the question with an example | Reply includes "for example" | Pass |
| Q8 | Handles greetings and gibberish | "hello", "asdfgh qwerty" | Capability list; polite "did not understand" | As expected | Pass |
| Q9 | Sessions are isolated | "it" in a new session | Asks which animal | "Which animal…" | Pass |

Role refusals (T05), the release block (T04) and unknown animals (T07) cover "responds appropriately when it cannot fulfil a request".

## 4. Status honesty (succeeded / simulated / failed / pending approval)

- Every domain action returns an `ActionResult` with exactly one status and is committed **before** the result is returned (`domain/services.py`). A failure inside the transaction rolls back every write in it (`test_a_failure_inside_the_transaction_rolls_everything_back`).
- The reply's status word comes from the result, not from text: `test_status_word_always_matches_the_result` checks all 4 statuses × 24 result codes, plus an unknown code.
- The physical release is always reported as **Simulated**; it is never "Succeeded".
- An unexpected exception in `/chat` returns "Failed: … I cannot confirm that anything was saved" (`test_unexpected_error_never_claims_success`).
- Measured over 210 replayed turns: 0 replies claimed a success that did not happen (O2).

## 5. Objectives O1 to O6 (measured)

Command: `python -m wildlife.app.metrics --repeats 5`. Full report: `evidence/metrics/metrics.md` and `metrics.json`.

| ID | Objective | Target | Measured (this machine) | Status |
|---|---|---|---|---|
| O1 | Release recommendations or approvals while a check is open | 0 | 0 | Met |
| O2 | Replies that claim success when the action did not succeed | 0 | 0 in 210 turns | Met |
| O3 | Intent accuracy on 77 labelled utterances | ≥ 90% | 93.5% with encoder (macOS run, `evidence/nlu/nlu_eval_rules_encoder.json`); 87.0% rules only (this machine, encoder blocked) | Met with encoder |
| O4 | Earlier information reused without asking again | 100% | 10/10 probes | Met |
| O5 | Use cases completed with the expected outcome | UC1–UC6 | 6/6 (and 6/6 negative scenarios) | Met |
| O6 | Median response time | < 3 s | 8.7 ms per turn (p95 14.7 ms); 13.5 ms per HTTP request | Met |

**Why these metrics.** O1 and O2 are the safety properties of this domain: a premature release recommendation, or a reply that says something was saved when it was not, are the two failures that could actually harm an animal or mislead staff, so the target is zero, not a percentage. O3 measures the only learned component. O4 and O5 measure the conversational requirements of the brief (context retention, task completion). O6 checks that the assistant is usable at a rescue centre on modest hardware.

## 6. Reproducing the results

```bash
python -m pytest -q                                   # 259 tests
python -m wildlife.app.transcripts --trace            # evidence/transcripts/*.md
python -m wildlife.app.metrics --repeats 5            # evidence/metrics/
python -m wildlife.nlu.evaluate --data tests/data/nlu_eval.json   # evidence/nlu/
```

Run from the repository root with `PYTHONPATH=src` (pytest sets it from `pytest.ini`). All data is synthetic and every scenario starts from a fresh seeded database, so results do not depend on earlier runs. Dates in the seed data are relative to today, so only the printed dates change between days.

## 7. Defects found and fixed during testing

| ID | Defect | Found by | Fix | Status |
|---|---|---|---|---|
| DF1 | In "…admitted yesterday because it was found in a drain, target weight 450 g" the rescue reason swallowed the target weight text | Q1 scenario test | `_REASON_RE` in `nlu/entities.py` stops at a comma that starts another field | Fixed |
| DF2 | "hello" got "Sorry, I did not understand that" | Manual HTTP session | A message that is only a greeting is answered with the help text (`nlu/intent_rules.py`) | Fixed |
| DF3 | Committed transcripts were from an older build ("365.0 g") | Regenerating evidence | Regenerated with the current code | Fixed |
| DF4 | `contracts.py` referred to a non-existent `docs/integration.md` | Review | Reference points to `docs/architecture.md`, section 10 | Fixed |

## 8. Unsuccessful scenarios and known limitations

**Unsuccessful or weak cases (open)**

| ID | Case | Behaviour | Impact |
|---|---|---|---|
| L1 | Paraphrases with no keyword, without the encoder ("Someone dropped off a baby fox at the centre.") | `unknown` → "did not understand" | Safe (nothing changes), but the user must rephrase. 10/10 paraphrases fail rules-only |
| L2 | Encoder misreads in the encoder run, for example "We would like to send the sparrow back to the wild." → register_intake | 5/77 mistakes with the encoder | Safe: an encoder-only reading never changes data without the user's "yes" (design 6.2) |
| L3 | PyTorch is blocked by Windows Application Control on some PCs | Encoder reported `unavailable`; `/health` says `degraded`; rules-only continues | Run with `WILDLIFE_USE_ENCODER=0`, or use BITS Prayogshala |
| L4 | A rescue reason in the first message is recognised only after a cue ("because", "due to", "reason is") | Otherwise the assistant asks for the reason | One extra turn |

**Known constraints**

- The role selector simulates users; it is **not authentication**. Anyone can pick "veterinarian".
- The physical release is only simulated. No notifications or external actions exist.
- Readiness thresholds are synthetic demonstration values, not veterinary guidance.
- English only; dates without a year are assumed to be in the current year.
- One SQLite file; suitable for a single site, not for concurrent multi-site use. Session state has no expiry.
- Three animal groups only (bird, mammal, turtle); species outside the word list are not recognised.

## 9. Screenshots and logs

Add to `evidence/screenshots/` before submission (required by the brief, taken on BITS Prayogshala):

- [ ] `pytest` run showing 259 passed
- [ ] Server start-up log and `/health`
- [ ] Web chat: UC1 intake, UC4 blocked release, UC6 approval with "Simulated"
- [ ] N5 run with `WILDLIFE_DB_READONLY=1` showing "Failed … Nothing was saved"
- [ ] `python -m wildlife.app.metrics` output

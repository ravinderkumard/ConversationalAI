# NLU module (Member 1): input handling, intent and entities

**Task:** 13 in TASK_PLAN.md. **Design:** docs/architecture.md, sections 4, 6 and 7.
**Owner:** Member 1 (Ravinder Kumar).

## What it does

`parse(text, today) -> ParseResult` turns one user message into an intent, a confidence, a source and entities. It never reads or writes the database.

```text
app/pipeline.py  ->  parse()  ->  dialogue/manager.py  ->  domain/services.py  ->  app/responses.py

inside parse():  clean -> extract entities -> rules -> (short answer?) -> encoder -> ParseResult
```

| File | Responsibility |
|---|---|
| `src/wildlife/contracts.py` | Shared types (`ParseResult`, `ActionResult` and others). **Shared by all members.** |
| `src/wildlife/nlu/preprocess.py` | Reject non-text, empty and over-long (over 500 characters) input; normalise Unicode and quotes; expand contractions |
| `src/wildlife/nlu/entities.py` | Pattern and word-list extraction (see the entity table below) |
| `src/wildlife/nlu/intent_rules.py` | Ordered rules. The first match wins, so the order is part of the design. |
| `src/wildlife/nlu/intent_encoder.py` | Fallback: nearest example by cosine similarity with `all-MiniLM-L6-v2` |
| `src/wildlife/nlu/parser.py` | Ties the steps together; short-answer check; thread-safe encoder loading; settings from environment variables |
| `src/wildlife/nlu/evaluate.py`, `tune.py` | Accuracy measurement and threshold selection |
| `src/wildlife/nlu/data/intent_examples.json` | The encoder's example sentences (96, covering 12 intents) |
| `tests/nlu/`, `tests/data/nlu_dev.json`, `tests/data/nlu_eval.json` | 93 unit tests; 34 dev and 77 evaluation utterances |

### Intents

There are 16: `register_intake`, `record_observation`, `check_readiness`, `show_history`, `list_animals`, `grant_clearance`, `refuse_clearance`, `request_release`, `approve_release`, `reject_release`, `help`, `out_of_scope`, `confirm`, `deny`, `cancel`, `unknown`.

`confirm`, `deny` and `cancel` come only from rules. `unknown` means nothing matched.

## Interface for the other modules

```python
from wildlife.nlu import parse, encoder_status
result = parse("Update BRD-0007, weight is 365 g today.", today=date(2026, 12, 7))
# ParseResult(intent="record_observation", confidence=1.0, source="rule",
#             entities={"animal_id": "BRD-0007", "weight_g": 365.0, "date": "2026-12-07"}, errors=[])
```

- `source` is `"rule"`, `"encoder"` or `"none"`.
- `confidence` is 1.0 for a rule, 0.8 for an observation inferred from its data, the similarity score for the encoder (also when it is below the threshold), and 0.0 otherwise.
- `intent` is `"unknown"` when nothing matched. The original wording is in `result.text`, which is used for free-text answers such as the rescue reason.
- `errors` can hold `empty_input`, `too_long`, `invalid_type`, `invalid_date`, `multiple_weights`, `encoder_unavailable`.
- Dates are ISO strings. Weights are in grams.

### Entities returned

| Key | Example | Notes |
|---|---|---|
| `animal_id` / `animal_ids` | `BRD-0007` | Case, spacing and zero padding are normalised |
| `species`, `animal_group` | `barn owl`, `bird` | Groups are `bird`, `mammal`, `turtle` |
| `weight_g`, `target_weight_g` | `365.0`, `420.0` | kg converted. Negative values are passed on for the domain to reject (N2). |
| `weight_candidates` | `[310.0, 365.0]` | Several different weights: none is chosen, so the dialogue asks |
| `unit_assumed` | `True` | A number with no unit was read as grams. **Not used by any other module yet.** |
| `number` | `420.0` | The whole message is one number |
| `date` | `2026-12-03` | Needs `today` for "yesterday", "3 days ago", "tomorrow" and a missing year |
| `test_kind` | `flight` | `flight`, `mobility`, `swim`, `swim_mobility`, `movement` |
| `test_result` | `pass` / `fail` | A mixed message is read as `fail`. A one-word reply ("passed") counts. |
| `feeding` | `independent` / `not_independent` | A one-word reply ("independent") counts |
| `adverse` | `True` | Setback words |
| `refers_to_current` | `True` | "it", "him", "that one". **Not used:** the dialogue uses the current animal whenever a message names none. |
| `note`, `reason` | text | Kept only for intents where they make sense |

## How the other modules use the result

Checked against the code on 9 Dec 2026.

| Behaviour | Where |
|---|---|
| Input errors (`empty_input`, `too_long`, `invalid_type`) get their own reply | `dialogue/manager.py` |
| An encoder result that would change data is confirmed with the user first. Read-only requests run directly. | `dialogue/manager.py`, `_start` |
| An encoder result is never accepted as "yes", "no" or "cancel" | `dialogue/manager.py`, `_route` |
| A bare answer ("420 g", "yesterday", "the owl") fills the slot that was asked for | `dialogue/manager.py`, `_fill_intake`, `_fill_observation` |
| An explicit ID wins over a species word, which wins over the current animal. "Turtle" matches the whole turtle group. | `dialogue/resolver.py` |
| `movement`, or no test kind, becomes the group's test. A turtle needs both swim and mobility. A test that does not fit the group is rejected. | `domain/services.py`, `domain/readiness.py` |
| Negative weights and future dates are rejected | `domain/services.py`, `validate_value` |
| The encoder is loaded when the service starts, and its state is shown in `/health` | `app/api.py` |

The three points left open in the first version (the movement-test mapping, the group names and bare answers) are now handled as above.

## Run it

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
export PYTHONPATH=src
.venv/bin/python -m pytest tests/nlu -q                                  # 93 tests
.venv/bin/python -m wildlife.nlu.evaluate --data tests/data/nlu_eval.json --rules-only
.venv/bin/python -m wildlife.nlu.evaluate --data tests/data/nlu_eval.json
.venv/bin/python -m wildlife.nlu.tune --data tests/data/nlu_dev.json
```

Settings: `WILDLIFE_USE_ENCODER=0` runs on rules only; `WILDLIFE_ENCODER_MODEL`; `WILDLIFE_ENCODER_THRESHOLD` (default 0.40). The first encoder run downloads the model (about 90 MB) from Hugging Face.

## Results (7 Dec 2026, on the developer's Mac)

Environment: macOS arm64, Python 3.12.14, numpy 2.5.5, torch 2.15.0, sentence-transformers 6.3.0, `sentence-transformers/all-MiniLM-L6-v2`, threshold 0.40, CPU. Reports are saved in `evidence/nlu/`. Two consecutive runs gave identical results.

| Configuration   | Correct | Accuracy        | Phrased as the rules expect | Paraphrased |
| --------------- | ------- | --------------- | --------------------------- | ----------- |
| Rules only      | 67 / 77 | 87.0%           | 67 / 67                     | 0 / 10      |
| Rules + encoder | 72 / 77 | **93.5%** | 67 / 67                     | 5 / 10      |

The target for O3 is at least 90%, so it is met on this set. **Read it with care:**

- The rules are checked against 67 sentences written in the same style as the rules. Only the 10 paraphrases say anything about the encoder, and it got 5 of them.
- The same person wrote the rules, examples and tests. The group should add 20 or more fresh utterances from different members before the number goes in the report.
- Three rule fixes were made after seeing the evaluation set ("put the hedgehog forward", "sign off" for medical sign-off, "can you help"). The report should say so. The fresh utterances will show whether they generalise.
- The threshold was chosen on only 8 encoder cases in the dev set, so it is weakly supported. The sweep is in `evidence/nlu/threshold_sweep.json`.
- The median parse time of 0.03 ms is dominated by the rules. On the encoder path it was 4.1 ms median and 8.8 ms maximum (one sentence parsed 50 times on 9 Dec), and loading the already downloaded model took 3.3 s. Time both again on Prayogshala for O6.

**Encoder mistakes seen:** "We would like to send the sparrow back to the wild" was read as `register_intake`, and "The kestrel managed to feed itself" as `check_readiness`. That is why an encoder result is confirmed with the user before data changes. A wrong **rule** match has no such safeguard (see Known defects).

## Changes made during integration (8 Dec 2026)

- A one-word answer ("pass", "failed", "independent") is now returned as an entity.
- "note for BRD-0007: ..." now captures the note.
- "tomorrow" is returned as a future date, so the domain rejects it instead of using today.
- A message with two different weights is now recognised as an observation.
- An encoder failure during classification no longer stops the turn; loading is thread-safe.

The evaluation results above did not change (67/77 rules only, 72/77 with the encoder), and were reproduced on 9 Dec.

## Known defects (found in review on 9 Dec 2026, not yet fixed)

| # | Severity | Input | What happens | Expected |
|---|---|---|---|---|
| 1 | **High** | "Do not approve it." / "I cannot approve this." (veterinarian, recommendation pending) | Read as `approve_release`. The approval is recorded and the reply says "Succeeded". | Rejected, or ask what is meant |
| 2 | **High** | "I don't want to release it." (coordinator) | Read as `request_release`. A recommendation is created if all checks pass. | No recommendation |
| 3 | Medium | "MAM-0003 did not fail the mobility test." | Recorded as `fail`, which can invalidate the clearance | `pass`, or ask |
| 4 | Low | "release notes please" | Read as `request_release` | `unknown` |

"It is not approved" is also read as an approval. Defects 1 and 2 were reproduced end to end on a temporary database; 3 and 4 at parser level only. The cause of 1 and 2 is that the approve and release rules look for the verb without checking for a negation before it. "Don't approve the release" and "Do not clear MAM-0003" are handled correctly. None of the 93 NLU tests or the 77 evaluation utterances covers these cases.

## Known limitations

- Rules and word lists are English only and cover the species in `entities.py`. A new species needs a list entry.
- A message with two requests ("register an owl and check BRD-0006") gets one intent, whichever rule comes first.
- A number with no unit is read as grams, which could be wrong if someone means kg. The user is not warned.
- Numbers in words ("half a kilo") are not read.
- "What is BRD-0006's weight?" is not matched by any rule.
- "Today's" and "this morning" both map to the current date.
- Dates are day-first (03/12/2026 is 3 December).
- Intent names are plain strings in several files, with no shared enum, so a misspelling would not be detected.
- The encoder takes the single nearest example, with no margin check between the two best intents.
- The encoder needs network access once to download the model. If it is unavailable the parser continues on rules only and reports `encoder_unavailable`.
- Not yet run on BITS Prayogshala.

## Challenge and resolution (for the video)

**Challenge:** digits inside an animal ID (`BRD-0007`) and inside dates were being read as weights, so "Update BRD-0007, weight is 365 g" could return the wrong number.
**Resolution:** each extractor blanks out the text it has used before the next one runs (IDs, then dates, then weights), and unit tests cover these cases.

## AI assistance

This module was drafted using Claude (Claude Code).

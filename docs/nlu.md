# NLU module (Member 1): input handling, intent and entities

**Task:** 13 in TASK_PLAN.md. **Design:** docs/architecture.md, sections 4, 6 and 7.
**Owner:** Member 1 (Ravinder Kumar).

## What it does

`parse(text, today) -> ParseResult` turns one user message into an intent, a confidence, a source and entities. It never reads or writes the database.

| File                                                                      | Responsibility                                                                                |
| ------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `src/wildlife/contracts.py`                                             | Shared types (`ParseResult`, `ActionResult` and others). **Shared by all members.** |
| `src/wildlife/nlu/preprocess.py`                                        | Reject non-text, empty and over-long input; normalise Unicode and quotes; expand contractions |
| `src/wildlife/nlu/entities.py`                                          | Pattern and word-list extraction (see the entity table below)                                 |
| `src/wildlife/nlu/intent_rules.py`                                      | Ordered rules. The first match wins, so the order is part of the design.                      |
| `src/wildlife/nlu/intent_encoder.py`                                    | Fallback: nearest example by cosine similarity with `all-MiniLM-L6-v2`                      |
| `src/wildlife/nlu/parser.py`                                            | Ties the steps together; reads settings from environment variables                            |
| `src/wildlife/nlu/evaluate.py`, `tune.py`                             | Accuracy measurement and threshold selection                                                  |
| `src/wildlife/nlu/data/intent_examples.json`                            | The encoder's example sentences (96)                                                          |
| `tests/nlu/`, `tests/data/nlu_dev.json`, `tests/data/nlu_eval.json` | 93 unit tests; 34 dev and 77 evaluation utterances                                            |

## Interface for the other modules

```python
from wildlife.nlu import parse, encoder_status
result = parse("Update BRD-0007, weight is 365 g today.", today=date(2026, 12, 7))
# ParseResult(intent="record_observation", confidence=1.0, source="rule",
#             entities={"animal_id": "BRD-0007", "weight_g": 365.0, "date": "2026-12-07"}, errors=[])
```

- `source` is `"rule"`, `"encoder"` or `"none"`. **Member 2:** when it is `"encoder"`, ask the user to confirm before acting (design section 6.2).
- `intent` is `"unknown"` when nothing matched. The original wording is in `result.text`. Use it when the user is answering a free-text question such as the rescue reason.
- `errors` can hold `empty_input`, `too_long`, `invalid_type`, `invalid_date`, `multiple_weights`, `encoder_unavailable`.
- `encoder_status()` is for `/health` (**Member 4**).
- Dates are ISO strings. Weights are in grams.

### Entities returned

| Key                                | Example                               | Notes                                                                      |
| ---------------------------------- | ------------------------------------- | -------------------------------------------------------------------------- |
| `animal_id` / `animal_ids`     | `BRD-0007`                          | Case, spacing and zero padding are normalised                              |
| `species`, `animal_group`      | `barn owl`, `bird`                | Groups are `bird`, `mammal`, `turtle`                                |
| `weight_g`, `target_weight_g`  | `365.0`, `420.0`                  | kg converted. Negative values are passed on for the domain to reject (N2). |
| `weight_candidates`              | `[310.0, 365.0]`                    | Several different weights: none is chosen, so the dialogue asks            |
| `unit_assumed`                   | `True`                              | A number with no unit was read as grams                                    |
| `number`                         | `420.0`                             | The whole message is one number                                            |
| `date`                           | `2026-12-03`                        | Needs `today` for "yesterday", "3 days ago", missing year                |
| `test_kind`                      | `flight`                            | `flight`, `mobility`, `swim`, `swim_mobility`, `movement`        |
| `test_result`                    | `pass` / `fail`                   | A mixed message is read as `fail`                                        |
| `feeding`                        | `independent` / `not_independent` |                                                                            |
| `adverse`, `refers_to_current` | `True`                              | Setback words; "it", "him", "that one"                                     |
| `note`, `reason`               | text                                  | Kept only for intents where they make sense                                |

**Open points for the group**

- **Member 3:** the domain must map `movement` (generic) to the right check by animal group, and decide whether a turtle's `swim` or `mobility` alone satisfies the "swim and mobility" check. NLU reports only what the user said.
- **Members 2 and 3:** agree on the group names `bird`, `mammal`, `turtle` in the schema.
- A bare answer such as "420 g", "yesterday" or "the owl" comes back as `intent="unknown"` with entities filled. The dialogue manager decides what it answers, using `awaiting`.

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
- The median parse time of 0.03 ms is dominated by the rules. Encoder cases take longer and should be timed on Prayogshala for O6.

**Encoder mistakes seen:** "We would like to send the sparrow back to the wild" was read as `register_intake`, and "The kestrel managed to feed itself" as `check_readiness`. That is why an encoder result is confirmed with the user before data changes.

## Changes made during integration (8 Dec 2026)

- A one-word answer ("pass", "failed", "independent") is now returned as an entity.
- "note for BRD-0007: ..." now captures the note.
- "tomorrow" is returned as a future date, so the domain rejects it instead of using today.
- A message with two different weights is now recognised as an observation.
- An encoder failure during classification no longer stops the turn; loading is thread-safe.

The evaluation results below did not change (67/77 rules only, 72/77 with the encoder).

## Known limitations

- Rules and word lists are English only and cover the species in `entities.py`. A new species needs a list entry.
- A message with two requests ("register an owl and check BRD-0003") gets one intent, whichever rule comes first.
- `unit_assumed` weights are read as grams, which could be wrong if someone means kg.
- "Today's" and "this morning" both map to the current date.
- Dates are day-first (03/12/2026 is 3 December).
- The encoder needs network access once to download the model. If it is unavailable the parser continues on rules only and reports `encoder_unavailable`.

## Challenge and resolution (for the video)

**Challenge:** digits inside an animal ID (`BRD-0007`) and inside dates were being read as weights, so "Update BRD-0007, weight is 365 g" could return the wrong number.
**Resolution:** each extractor blanks out the text it has used before the next one runs (IDs, then dates, then weights), and unit tests cover these cases.

## AI assistance

This module was drafted using Claude (Claude Code).

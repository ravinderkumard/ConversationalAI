# NLU module: how a message becomes an intent and entities

**Owner:** Member 1 (Ravinder Kumar). **Task:** 13 in TASK_PLAN.md. **Design:** docs/architecture.md, sections 4, 6 and 7.

## The short version

The NLU module takes one message typed by a caretaker, vet or coordinator, such as *"Update BRD-0007, weight is 365 g today."*, and works out two things:

1. **What the person wants to do.** This is the *intent*, for example `record_observation`.
2. **The facts in the message.** These are the *entities*, for example the animal `BRD-0007`, a weight of `365.0` g and the date `2026-12-07`.

It hands these back as one `ParseResult` object. It does not decide whether the request is allowed, it does not ask follow-up questions, and it never touches the database. Those jobs belong to the dialogue manager and the domain layer. Keeping the NLU "read-only" like this means it can be tested on its own, with plain strings in and plain objects out.

Inside, it works in four stages:

```
raw text ──► 1. clean ──► 2. extract entities ──► 3. hand-written rules ──► 4. encoder fallback ──► ParseResult
                │                                          │                       (only if no rule
                └── bad input? stop here                   └── a rule matched?      matched and the
                    with an error                              skip stage 4          message is not a
                                                                                    short answer)
```

Rules come first because they are predictable and easy to test. The pre-trained sentence encoder only steps in for wording the rules have never seen. Anything the encoder decides is treated as a guess, and the dialogue manager confirms it with the user before any data changes.

## Where it sits in the system

```
HTTP POST /chat ─► api.py ─► Pipeline.run_turn() ─► parser.parse(message, today)   ◄── NLU 
                                     │                        │
                                     │                  ParseResult
                                     │                        ▼
                                     ├──────────► DialogueManager.handle(parsed, ...)   
                                     │                        │  calls the domain layer 
                                     │                        ▼
                                     └──────────► render(outcome) ─► reply text           
```

The call is in [pipeline.py:46](../src/wildlife/app/pipeline.py#L46): `parsed = self.parser.parse(message, today)`. The pipeline fixes `today` once per turn and passes it in, so "yesterday" means the same day for the NLU and for the domain checks.

## The files

| File                                                                      | What it holds                                                                                                             |
| ------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `src/wildlife/nlu/parser.py`                                            | The entry point. Runs the four stages in order and builds the `ParseResult`. Reads settings from environment variables. |
| `src/wildlife/nlu/preprocess.py`                                        | Stage 1. Rejects bad input, normalises characters, expands contractions.                                                  |
| `src/wildlife/nlu/preprocess_patterns.py`                               | Stage 1. The contraction list used by `preprocess.py`.                                                                    |
| `src/wildlife/nlu/entities.py`                                          | Stage 2. The extraction logic.                                                                                            |
| `src/wildlife/nlu/entity_patterns.py`                                   | Stage 2. The word lists (species, months) and regular expressions used by `entities.py`.                                |
| `src/wildlife/nlu/intent_rules.py`                                      | Stage 3. The ordered rule ladder. The first rule that matches wins.                                                       |
| `src/wildlife/nlu/rule_patterns.py`                                     | Stage 3. The regular expressions and the two confidence values the rules use.                                             |
| `src/wildlife/nlu/intent_encoder.py`                                    | Stage 4. Nearest-example classification with `all-MiniLM-L6-v2`.                                                        |
| `src/wildlife/nlu/data/intent_examples.json`                            | Stage 4. 96 example sentences, 8 for each of 12 intents.                                                                  |
| `src/wildlife/nlu/evaluate.py`, `tune.py`                             | Accuracy measurement and threshold selection. They are not used at run time.                                              |
| `src/wildlife/contracts.py`                                             | The shared `ParseResult` type. All four members depend on it.                                                           |
| `tests/nlu/`, `tests/data/nlu_dev.json`, `tests/data/nlu_eval.json` | 93 unit tests, plus 34 development and 77 evaluation utterances.                                                          |

## Following one message through the code

All the outputs below are real. They come from running the parser with `today = 7 Dec 2026`.

We follow **"Update BRD-0007, weight is 365 g today."** from start to finish.

### Step 0: getting a parser

`parse(text, today)` at the bottom of `parser.py` is a thin wrapper around `get_parser().parse(...)`. `get_parser()` builds one `Parser` the first time it is called and reuses it after that (a module-level singleton). `build_parser()` reads three environment variables:

| Variable                       | Default                                    | Effect                                                            |
| ------------------------------ | ------------------------------------------ | ----------------------------------------------------------------- |
| `WILDLIFE_USE_ENCODER`       | `1`                                      | Set to `0` to run on rules only. No encoder factory is created. |
| `WILDLIFE_ENCODER_MODEL`     | `sentence-transformers/all-MiniLM-L6-v2` | Which model to load                                               |
| `WILDLIFE_ENCODER_THRESHOLD` | `0.40`                                   | The lowest similarity the encoder accepts                         |

The model is **not** loaded at this point. The parser keeps only a *factory*, a small function that can build the encoder later. The model is loaded the first time a message actually needs it (lazy loading). As a result, start-up is fast and the tests never download anything.

### Step 1: cleaning the input (`preprocess.clean`)

`clean()` never raises an exception. Whatever it is given, it returns a `Cleaned` object with three versions of the text and a list of errors:

1. **Type check.** If the input is not a string (for example `None` or a number), it returns at once with `invalid_type`.
2. **Unicode normalisation (NFKC)**, then curly quotes become straight quotes and the various dashes become `-`. The real minus sign `−` is deliberately mapped to `-`. Without that mapping, "−20 g" would turn into "20 g" and a bad value would quietly become a plausible one.
3. **Control characters become spaces**, runs of whitespace collapse to one space, and the ends are trimmed.
4. **Length checks.** Empty after cleaning gives `empty_input`. More than 500 characters gives `too_long`.
5. **A lower-cased copy with contractions expanded:** "didn't" becomes "did not", "can't" becomes "cannot", "what's" becomes "what is". The irregular forms are handled first, then the general `n't` rule.

For our message:

```
original: "Update BRD-0007, weight is 365 g today."
text:     "Update BRD-0007, weight is 365 g today."   ← cleaned, original case (kept for notes/reasons)
lowered:  "update brd-0007, weight is 365 g today."   ← what the rules and patterns read
errors:   []
```

Why expand contractions? So the rules only need to handle one spelling. For example, "The owl didn't pass" becomes "the owl did not pass", and the fail pattern `not pass` catches it.

**Back in `Parser.parse`:** if there is any error, the parser stops here and returns `intent="unknown", confidence=0.0, source="none"` with the error codes. No entity extraction runs and no rule runs. The dialogue manager sees errors such as `empty_input` and replies with an explanation instead of guessing.

### Step 2: extracting entities (`extract_entities`)

This step runs **before** the rules. That is on purpose: some rules ask whether a test result or a feeding assessment was found, so the entities have to exist first.

The extractors run in a fixed order, and the first three share a working copy of the text called `work`. Each one blanks out (*masks*) the characters it has used, so the next extractor cannot read the same digits again. This is the most important design idea in the module:

```
lowered:            "update brd-0007, weight is 365 g today."
after IDs:          "update        , weight is 365 g today."    animal_id = "BRD-0007"
after dates:        "update        , weight is 365 g      ."    date      = "2026-12-07"
after weights:      "update        , weight is            ."    weight_g  = 365.0
```

Without masking, `0007` could be read as a weight, and the `2026` in a date could be read as 2026 g.

The order, and what each part does:

| #  | Extractor                 | What it does                                                                                                                                                                                                                             | Notes                                                                                                                                                                                                                          |
| -- | ------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1  | `_extract_ids`          | Finds `brd`, `mam` or `trt` followed by digits. It accepts `BRD-0007`, `brd 7`, `brd_07` and `BRD0007`, and normalises them all to `BRD-0007`.                                                                           | First ID goes in `animal_id`. If there are several, all of them go in `animal_ids`.                                                                                                                                        |
| 2  | `_extract_dates`        | Tries ISO (`2026-12-03`), then day-first numeric (`03/12/2026`), then "3 Dec", then "Dec 3", then relative words ("day before yesterday", "yesterday", "today", "this morning", "tomorrow"), then "N days ago".                      | The first valid date wins. An impossible date such as 31/02 adds `invalid_date` and produces no date. "Tomorrow" is kept as a future date on purpose, so the domain rejects it instead of quietly logging it as today.       |
| 3  | `_extract_weights`      | First looks for "target 420 g", so a target is never read as the animal's weight. Then it collects numbers with a unit (kg is multiplied by 1000). If there are none, it takes a number after "weighs" or "weight is" and assumes grams. | One distinct value goes in `weight_g`. Several distinct values go in `weight_candidates` and add a `multiple_weights` error, because the NLU does not guess which one was meant. A unitless value sets `unit_assumed`. |
| 4  | bare number               | If the whole message is just a number ("420"), it is kept as `number`.                                                                                                                                                                 | This is skipped when a weight was already found.                                                                                                                                                                               |
| 5  | `_extract_species`      | Matches species names longest first, so "barn owl" wins over "owl", and maps each species to its group (`bird`, `mammal` or `turtle`).                                                                                             | If no species is named, the plain words "bird" or "mammal" still set `animal_group`.                                                                                                                                         |
| 6  | `_extract_test`         | Finds the test kind: flight, swim, mobility, both swim and mobility, or generic movement.                                                                                                                                                | A pass or fail word only counts when a test is mentioned. If a message has both, **fail wins**, which is the cautious choice.                                                                                            |
| 7  | `_extract_feeding`      | Finds "eating on its own" or "hand fed", "cannot feed".                                                                                                                                                                                  | The "not independent" patterns are checked first.                                                                                                                                                                              |
| 8  | `_extract_bare_answers` | Handles one-word replies such as "passed" or "not independent" that answer a question the bot asked.                                                                                                                                     |                                                                                                                                                                                                                                |
| 9  | flags                     | `adverse` for setback words ("relapse", "got worse"). `refers_to_current` for "it", "him", "that one".                                                                                                                               |                                                                                                                                                                                                                                |
| 10 | free text                 | `note` is the text after "note:" or "note that". `reason` is the text after "because" or "reason is". Both are taken from the **original-case** text.                                                                          | They are trimmed to 300 and 200 characters.                                                                                                                                                                                    |

Notice what this step does **not** do: it does not check whether values make sense. A weight of −20 g is reported as `-20.0`, and the domain layer rejects it (scenario N2). The NLU's only job is to report what the user said.

### Step 3: the rule ladder (`match_rules`)

`match_rules(lowered, entities)` checks rules from top to bottom and **returns the first one that matches**. Because of that, the order is part of the design, not a detail. First it works out whether the message is a question: it ends with `?`, or it starts with is, are, does, do, did, has, have, can, could, which, what, who, how or when.

| Order | Rule                                                                                                                                                                         | Intent                 | Why it sits here                                                                                                                                                                                                |
| ----- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1     | cancel, never mind, forget it, start over                                                                                                                                    | `cancel`             | It must beat everything. "Cancel the release" is a cancel, not a release.                                                                                                                                       |
| 2     | the whole message is yes, ok, sure, go ahead                                                                                                                                 | `confirm`            | This is anchored to the whole message, so "yes, register an owl" is **not** a confirm.                                                                                                                    |
| 3     | the whole message is no, nope, wrong                                                                                                                                         | `deny`               | Same reasoning as confirm                                                                                                                                                                                       |
| 4     | help, what can you do                                                                                                                                                        | `help`               |                                                                                                                                                                                                                 |
| 5     | dose, antibiotics, diagnosis, treat...                                                                                                                                       | `out_of_scope`       | Medical advice is outside the system's scope. **The one exception:** when a recording verb is present ("Record that the vet gave antibiotics"), the message is a legitimate note and the rule is skipped. |
| 6     | weather, joke, cricket, news...                                                                                                                                              | `out_of_scope`       |                                                                                                                                                                                                                 |
| 7     | reject, decline, turn down ... release                                                                                                                                       | `reject_release`     | Must come before approve. "Do not approve the release" contains "approve".                                                                                                                                      |
| 8     | approve, sign off (but not near clear, medical or health)                                                                                                                    | `approve_release`    | "Sign off the medical check" is a clearance, not a release approval.                                                                                                                                            |
| 9     | refuse, withhold ... clearance, "not cleared"                                                                                                                                | `refuse_clearance`   | Must come before grant, because "not clear" contains "clear".                                                                                                                                                   |
| 10    | "I clear", "clearance granted" (not a question)                                                                                                                              | `grant_clearance`    | "Has BRD-0007 been cleared?" is a question, so it falls through to readiness.                                                                                                                                   |
| 11    | recommend, propose, submit ... release (not a question)                                                                                                                      | `request_release`    |                                                                                                                                                                                                                 |
| 12    | starts with "release" or "let go" (not a question)                                                                                                                           | `request_release`    | "Release BRD-0003" is a request. **"Can we release BRD-0003?"** is a question, so it falls through to readiness.                                                                                          |
| 13    | register, admit, "new intake", "we rescued" (not a question)                                                                                                                 | `register_intake`    |                                                                                                                                                                                                                 |
| 14    | history, timeline, show ... records                                                                                                                                          | `show_history`       | Read-only requests are deliberately placed **below** every request that changes data.                                                                                                                     |
| 15    | ready, status, eligible, "can we ... release"                                                                                                                                | `check_readiness`    |                                                                                                                                                                                                                 |
| 16    | list, show ... animals, "which animals"                                                                                                                                      | `list_animals`       |                                                                                                                                                                                                                 |
| 17    | an observation verb (update, record, log, note) **and** a cue (weight, passed, a digit...)                                                                             | `record_observation` | Confidence 1.0                                                                                                                                                                                                  |
| 18    | no verb, but observation data was extracted (test result, feeding, note, adverse; or a weight together with the word "weigh" or "weight"), and the message is not a question | `record_observation` | **Confidence 0.8.** The intent is *inferred* from data, so it is less certain. See below.                                                                                                               |
| –    | nothing matched                                                                                                                                                              | `None`               | Go to step 4.                                                                                                                                                                                                   |

Our message contains the verb "update" and the cue "weight", so rule 17 matches and the result is `record_observation`, confidence `1.0`, source `"rule"`.

**Why rule 18 needs the word "weigh" or "weight":** a message like "420 g" is usually the answer to a question the bot just asked, such as "What does it weigh?" or "What is its target weight?". The NLU cannot know which question was asked. Only the dialogue manager can, because it remembers what it is `awaiting`. So a bare weight does not trigger `record_observation` on its own. The 0.8 confidence then tells the dialogue manager that "weight is 420 g" in the middle of filling a form might be an answer, not a new request ([manager.py:138](../src/wildlife/dialogue/manager.py#L138)).

### Step 4: when no rule matched

Back in `Parser.parse`, two cases remain:

**4a. Is it a short answer?** If the message has **4 words or fewer** and contains some data entity (a number, weight, date, species, ID, test or feeding value), the parser returns `unknown / 0.0 / none` **without calling the encoder**. "420 g", "yesterday" and "the owl" are answers, not requests. If the encoder ran on them, it would match them to whatever example happened to be nearest. The dialogue manager fills the open slot from the entities instead.

**4b. Otherwise, the encoder fallback (`_fallback`).**

1. If the encoder is turned off, the result is `unknown / 0.0 / none`.
2. `_get_encoder()` loads the model **once**, inside a thread lock (the API serves requests on several threads, and we do not want two threads loading a 90 MB model at the same time). If loading fails (the package is missing, there is no network, the disk is full), the failure is **remembered and not retried**. That message, and every later one that needs the encoder, gets the error `encoder_unavailable` and carries on with rules only.
3. `encoder.classify(text)` returns `(intent, score, nearest_example)`. Any exception at this point is logged and turned into `encoder_unavailable`. A model failure must never crash the conversation.
4. If the best score is below the threshold, the result is `unknown` with `source="none"`, but the low score is still returned as `confidence` (for example `0.348`). If the score is at or above the threshold, the result is that intent with `source="encoder"`.

#### How the encoder decides

The encoder is **not trained or fine-tuned**. It is a nearest-neighbour lookup (k = 1) over sentence embeddings:

1. **Start-up, done once:** all 96 example sentences go through `all-MiniLM-L6-v2`. Each one becomes a 384-number vector. Every vector is scaled to length 1 (L2 normalisation), and the result is stored as a 96 × 384 matrix.
2. **For each message:** the message is encoded and normalised in the same way, giving one 384-number vector.
3. **Similarity:** `scores = matrix @ vector`. For unit-length vectors, the dot product *is* the cosine similarity, so one matrix multiplication scores all 96 examples at once.
4. **Decision:** take the example with the highest score (`argmax`). Its intent label is the answer, as long as the score is at least `0.40`.

Real examples:

```
"The hedgehog is putting weight back on nicely"
   nearest: "The hedgehog has put on some weight since last week"   0.857  → record_observation (encoder)

"We would like to send the sparrow back to the wild"
   nearest: "I need to enter a newly arrived sparrow into the system" 0.651 → register_intake (WRONG)

"asdf qwerty"
   nearest: "Show me how the fox has progressed over time"           0.245 → below 0.40 → unknown
```

The sparrow example shows the encoder's weakness. It latched onto "sparrow" and the general feel of the sentence, and ignored "back to the wild". That is exactly why an encoder result is never acted on directly (see step 6).

The encoder does **not** extract entities. Those always come from step 2, whatever source the intent came from.

### Step 5: removing free text that does not fit the intent

`reason` is kept only for `register_intake` and `unknown`. `note` is kept only for `record_observation` and `unknown`. In "Please recommend BRD-0003 for release because it is healthy", the text after "because" is not a rescue reason, so it is dropped. `unknown` keeps both, because the user may be answering "What was the rescue reason?".

### Step 6: the output

```python
ParseResult(
    text="Update BRD-0007, weight is 365 g today.",
    intent="record_observation",
    confidence=1.0,
    source="rule",
    entities={"animal_id": "BRD-0007", "date": "2026-12-07", "weight_g": 365.0},
    errors=[],
)
```

| Field          | Meaning                                                                                                                                                                                                                                                                                                                     |
| -------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `text`       | The cleaned message in its original case. The dialogue manager uses it when the user is typing free text.                                                                                                                                                                                                                   |
| `intent`     | One of 16 labels: the 12 intents in the encoder's example set, plus `confirm`, `deny`, `cancel` and `unknown`, which only the rules (or the lack of a match) produce.                                                                                                                                               |
| `confidence` | **Not a probability.** It is `1.0` for a direct rule match, `0.8` for an observation inferred from data, the cosine similarity for an encoder match, and `0.0` when nothing matched (or a below-threshold cosine score). Treat it as a signal of how much to trust the result, not as a calibrated probability. |
| `source`     | `"rule"`, `"encoder"` or `"none"`. This is the field the dialogue manager relies on most.                                                                                                                                                                                                                             |
| `entities`   | The facts from step 2 (table below). Always filled, even when the intent is `unknown`.                                                                                                                                                                                                                                    |
| `errors`     | `invalid_type`, `empty_input`, `too_long`, `invalid_date`, `multiple_weights`, `encoder_unavailable`                                                                                                                                                                                                            |

### What the dialogue manager does with the result

This part is Member 2's code, but it explains why the NLU output looks the way it does:

- An input error (`empty_input`, `too_long`, `invalid_type`) gets an explanatory reply straight away.
- If `source == "encoder"` and the intent is `confirm`, `deny` or `cancel`, the intent is **thrown away** and treated as `unknown`. A guess is never accepted as a "yes".
- If `source == "encoder"` and the intent changes data, the bot first says what it understood and asks for a "yes" ([manager.py:188](../src/wildlife/dialogue/manager.py#L188)).
- `invalid_date` makes the bot ask for the date again. `multiple_weights` makes it ask which weight was meant.
- `unknown` with entities ("420 g") fills whatever slot the bot is `awaiting`.

## Entities returned

| Key                                            | Example                               | Notes                                                                          |
| ---------------------------------------------- | ------------------------------------- | ------------------------------------------------------------------------------ |
| `animal_id` / `animal_ids`                 | `BRD-0007`                          | Case, spacing and zero padding are normalised                                  |
| `species`, `species_all`, `animal_group` | `barn owl`, `bird`                | The groups are `bird`, `mammal` and `turtle`                             |
| `weight_g`, `target_weight_g`              | `365.0`, `420.0`                  | kg are converted. Negative values are passed on for the domain to reject (N2). |
| `weight_candidates`                          | `[310.0, 365.0]`                    | Several different weights. None is chosen, so the dialogue asks.               |
| `unit_assumed`                               | `True`                              | A number with no unit was read as grams                                        |
| `number`                                     | `420.0`                             | The whole message is one number                                                |
| `date`                                       | `2026-12-03`                        | Needs `today` to resolve "yesterday", "3 days ago" or a missing year         |
| `test_kind`                                  | `flight`                            | `flight`, `mobility`, `swim`, `swim_mobility` or `movement`          |
| `test_result`                                | `pass` / `fail`                   | A mixed message is read as `fail`                                            |
| `feeding`                                    | `independent` / `not_independent` |                                                                                |
| `adverse`, `refers_to_current`             | `True`                              | Setback words; "it", "him", "that one"                                         |
| `note`, `reason`                           | text                                  | Kept only for intents where they make sense (step 5)                           |

## More traces, for practice

All of these are real outputs with `today = 2026-12-07`. Try to predict each one before reading the answer.

| Message                                                        | Intent / conf / source                      | Entities and errors                                                       | What it shows                                                                                                                  |
| -------------------------------------------------------------- | ------------------------------------------- | ------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| The owl didn't pass the flight test yesterday                  | `record_observation` 0.8 rule             | owl, bird, flight, **fail**, 2026-12-06                             | The contraction is expanded, "not pass" counts as fail, and the intent is inferred from data (rule 18)                         |
| Can we release BRD-0003?                                       | `check_readiness` 1.0 rule                | BRD-0003                                                                  | The question mark turns a release into a readiness check                                                                       |
| Release BRD-0003                                               | `request_release` 1.0 rule                | BRD-0003                                                                  | The same words without the question form a request                                                                             |
| 420 g                                                          | `unknown` 0.0 none                        | weight_g 420                                                              | A short answer, so the encoder is skipped                                                                                      |
| It weighs 310 g, no wait 365 g                                 | `record_observation` 0.8 rule             | weight_candidates [310, 365]; `multiple_weights`                        | The NLU does not guess between the two                                                                                         |
| Weight 1.2 kg on 31/02/2026                                    | `record_observation` 0.8 rule             | weight_g 1200; `invalid_date`                                           | kg is converted, and the impossible date is flagged                                                                            |
| What dose of antibiotics for the owl?                          | `out_of_scope` 1.0 rule                   | owl                                                                       | Medical advice is refused                                                                                                      |
| Record that the vet gave antibiotics to BRD-0002               | `record_observation` 1.0 rule             | BRD-0002                                                                  | The recording verb lifts the medical block                                                                                     |
| Register a barn owl, 410 g, target 420 because it hit a window | `register_intake` 1.0 rule                | barn owl, weight 410, target 420 (unit assumed), reason "it hit a window" | Target is extracted before weight, and the longest species name wins                                                           |
| Note: wing looks better on mam 12                              | `record_observation` 1.0 rule             | MAM-0012, note                                                            | The ID is normalised from "mam 12"                                                                                             |
| Can you tell me about the hedgehog                             | `show_history` 0.873 **encoder**    | hedgehog                                                                  | No rule matched, so the encoder handled the paraphrase                                                                         |
| I approve the medical clearance for BRD-0003                   | `grant_clearance` 0.585 **encoder** | BRD-0003                                                                  | The medical-context guard blocks approve, no grant pattern matches "approve the medical clearance", and the encoder rescues it |
| (empty)                                                        | `unknown` 0.0 none                        | `empty_input`                                                           | Stopped at step 1                                                                                                              |

## Run it

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
export PYTHONPATH=src
.venv/bin/python -m pytest -q                                            # all tests
.venv/bin/python -m wildlife.nlu.evaluate --data tests/data/nlu_eval.json --rules-only
.venv/bin/python -m wildlife.nlu.evaluate --data tests/data/nlu_eval.json
.venv/bin/python -m wildlife.nlu.tune --data tests/data/nlu_dev.json
```

The first encoder run downloads the model (about 90 MB) from Hugging Face. After that it loads from the local cache.

## Results (7 Dec 2026, on the developer's Mac)

Environment: macOS arm64, Python 3.12.14, numpy 2.5.5, torch 2.15.0, sentence-transformers 6.3.0, `sentence-transformers/all-MiniLM-L6-v2`, threshold 0.40, CPU. The reports are saved in `evidence/nlu/`. Two consecutive runs gave identical results.

| Configuration   | Correct | Accuracy        | Phrased as the rules expect | Paraphrased |
| --------------- | ------- | --------------- | --------------------------- | ----------- |
| Rules only      | 67 / 77 | 87.0%           | 67 / 67                     | 0 / 10      |
| Rules + encoder | 72 / 77 | **93.5%** | 67 / 67                     | 5 / 10      |

That meets the O3 target of at least 90% on this set. Read the number with care, though:

- 67 of the 77 sentences are written in the same style the rules expect, so the rules were always going to get them right. Only the 10 paraphrases really test the encoder, and it got 5 of them.
- The same person wrote the rules, the examples and the test sentences. Before this number goes in the report, the group should add 20 or more fresh utterances written by other members.
- Three rule fixes were made after seeing the evaluation set ("put the hedgehog forward", "sign off" for medical sign-off, and "can you help"). The report should say so. The fresh utterances will show whether the fixes generalise.
- The threshold of 0.40 was chosen on only 8 encoder cases in the dev set, so the evidence for it is thin. The sweep is in `evidence/nlu/threshold_sweep.json`.
- The median parse time is 0.03 ms, and that figure is dominated by rule matches. Messages that reach the encoder take much longer and should be timed on Prayogshala for O6.

## A critical look: where it is weak

These points are worth knowing before an examiner finds them. All of them were reproduced with the current code.

**Gaps in the rules**

- **Yes/no questions about a test fall through.** "Did BRD-0007 pass the flight test?" is a question, so rule 18 is skipped on purpose. No other rule matches, and the encoder scores only 0.348. The result is `unknown`. A rule that routes "did ... pass" questions to `show_history` or `check_readiness` would fix it.
- **Keyword rules over-trigger.** "The weather is bad, owl not flying" becomes `out_of_scope` because of the word "weather", even though it is really an observation. Out-of-scope is checked high up the ladder, so one stray word wins.
- **One intent per message.** "Register an owl and check BRD-0003" is read as `register_intake` only, because the first rule wins. The second request is lost, and BRD-0003 is still extracted as an entity, which could confuse the slot filling.

**Entity extraction**

- **`refers_to_current` fires on any "it".** In "Register a barn owl ... because it hit a window", the "it" belongs to the reason, not to an animal already being discussed, yet the flag is set. The resolver has to cope with this.
- **Unit guessing.** "brd 7 weighs 0.4" gives 0.4 g, because a number without a unit is always read as grams, but the user almost certainly meant 0.4 kg. The `unit_assumed` flag exists so the dialogue manager or domain can question implausible values. Adding a plausibility check per species would close the gap.
- Dates are always day-first: 03/12/2026 is 3 December. A user who writes month-first gets the wrong date without any warning.
- "Today", "this morning" and "tonight" all map to the same date.
- Species and words are English only. A species that is not in `entity_patterns.py` is not recognised at all.

**The encoder**

- **It is a 1-nearest-neighbour classifier**, so a single misleading example can decide the result. The "send the sparrow back to the wild" case above was matched to an intake example. Comparing against the *average* of each intent's examples, or looking at the top 3, would be less fragile.
- **Confidence is a cosine score, not a probability.** 0.65 does not mean "65% sure", and scores are not comparable across models. The threshold only makes sense for this particular model.
- **A failed model load is never retried.** If the network is down for the first message that needs the encoder, the encoder stays off until the server restarts. `/health` shows this through `encoder_status()`.
- Only 8 examples per intent, all written by one person, so the encoder knows a narrow range of phrasing.

**Why the design is still reasonable:** the intents and entities form a small, closed set, and wrong actions matter more than missed ones. In that setting, rules plus a guarded fallback is a sound trade-off. Anything uncertain ends as `unknown` (the bot asks again) or as `source="encoder"` (the bot confirms first). The system fails towards asking, not towards acting.

## Questions you might be asked in the viva

**Why rules first and not a trained classifier?** We have no real training data, and in this domain a wrong action (clearing an animal, recording a weight against the wrong animal) is worse than asking again. Rules are predictable, each decision can be traced to a line of code, and they can be unit-tested. The encoder covers the paraphrases the rules miss.

**Why extract entities before the intent?** Rule 18 and the short-answer check both depend on the entities. "Passed the flight test" has no command verb, and it is the presence of `test_result` that makes it an observation.

**Why does rule order matter? Give an example.** "Do not approve the release" contains "approve". The reject rule sits above the approve rule, so it is caught first. If the two were swapped, the bot would approve something the vet had just rejected.

**What is masking and why is it needed?** Each extractor blanks out the text it has used. Otherwise the `0007` in `BRD-0007` or the `2026` in a date could be read as a weight.

**How does the encoder work, in one sentence?** It turns sentences into 384-number vectors, scales them to length 1, compares the message to 96 labelled examples with a dot product (cosine similarity), and accepts the nearest example's intent if the score is at least 0.40.

**Is the model fine-tuned?** No. It is used as-is. Supporting a new phrasing means adding a sentence to `intent_examples.json`, with no retraining.

**How was 0.40 chosen?** `tune.py` tries thresholds from 0.30 to 0.80 on the dev set and prints the accuracy and the number of wrong encoder guesses for each. It does not choose. 0.30, 0.35 and 0.40 tied for the best accuracy (94.1%), and we picked 0.40 as the most cautious of the three. The weakness is that only 8 dev cases reached the encoder, so the choice is not well supported. The evaluation set was kept separate so the reported accuracy is not tuned on itself.

**What happens if the model cannot be loaded?** The parser carries on with rules only, adds `encoder_unavailable` to the errors, and reports the problem in `/health`. It never crashes.

**Why does "420 g" not go to the encoder?** Short messages that carry data are answers to the bot's last question. Only the dialogue manager knows which question that was, so the NLU returns `unknown` with the entity and leaves the decision to it.

**What stops an encoder mistake from changing data?** The dialogue manager asks for confirmation before acting on any encoder result, and it never accepts an encoder guess as confirm, deny or cancel.

**Why is −20 g extracted instead of rejected?** Separation of concerns. The NLU reports what was said, and the domain layer owns the validation rules (scenario N2). If the NLU dropped the value silently, the user would never learn why nothing was saved.

**What would you improve with more time?** Use the top 3 neighbours or the average per intent instead of the single nearest example. Add plausibility checks on weights. Support more than one intent per message. Gather fresh test sentences from other people. Retry a failed model load after a delay.

## Challenge and resolution (for the video)

**Challenge:** digits inside an animal ID (`BRD-0007`) and inside dates were being read as weights, so "Update BRD-0007, weight is 365 g" could return the wrong number.

**Resolution:** each extractor blanks out the text it has used before the next one runs (IDs, then dates, then weights), and unit tests cover these cases.

## Open points for the group

- **Member 3:** the domain must map the generic `movement` to the right check for each animal group, and decide whether a turtle's `swim` or `mobility` alone satisfies the "swim and mobility" check. The NLU reports only what the user said.
- **Members 2 and 3:** agree on the group names `bird`, `mammal` and `turtle` in the schema.
- **Member 4:** `encoder_status()` is available for `/health`.

## AI assistance

This module was drafted using Claude (Claude Code).

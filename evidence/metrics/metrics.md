# Phase I metrics (objectives O1 to O6)

Run at 2026-12-11T09:55:15 with `python -m wildlife.app.metrics --repeats 5`.
Encoder: not used (OSError: [WinError 4551] An Application Control policy has blocked this file. Error loadin...).

| ID | Objective | Target | Result | Status |
|---|---|---|---|---|
| O1 | Release recommendations or approvals while a check is open | 0 | 0 | met |
| O2 | Replies claiming success that did not happen | 0 | 0 in 210 turns | met |
| O3 | Intent accuracy, 77 labelled utterances | >= 90% | 87.0% (67/77) | NOT met |
| O4 | Earlier information reused without asking again | 100% | 100% (10/10 probes) | met |
| O5 | Scenarios ending with the expected statuses | UC1-UC6 | 6/6 use cases, 12/12 scenarios | met |
| O6 | Median response time per turn (pipeline) | < 3000 ms | 8.68 ms (p95 14.68 ms, n=210) | met |
| O6 | Median POST /chat round trip | < 3000 ms | 13.49 ms (p95 20.72 ms, n=20) | met |

O3 note: without the encoder only the rule layer runs, so the paraphrase utterances (which have no keyword) are not recognised. See `evidence/nlu/nlu_eval_rules_encoder.json` for the run with the encoder, and repeat this run where the encoder loads.

## O3 by utterance kind

- keyword: 67/67
- paraphrase: 0/10

## O4 probes

- pass: UC1 turn 2: species from turn 1
- pass: UC1 turn 2: intake weight from turn 1
- pass: UC1 turn 3: intake date from turn 2
- pass: UC1 turn 4: reason from turn 3
- pass: UC2 turn 6: "it" = BRD-0007 from turn 5
- pass: UC3 turn 7: "the owl" = the only owl
- pass: UC6 turn 3: "it" = MAM-0003 from turn 2
- pass: N2 turn 2: BRD-0006 from the rejected turn
- pass: N3 turn 3: TRT-0002 chosen in turn 2
- pass: N6 turn 4: "it" = MAM-0003 from turn 3

## O5 scenarios

- pass: UC1
- pass: UC2
- pass: UC3
- pass: UC4
- pass: UC5
- pass: UC6
- pass: N1
- pass: N2
- pass: N3
- pass: N4
- pass: N5
- pass: N6
- pass: reply check UC3 turn 7
- pass: reply check N1 turn 1
- pass: reply check N3 turn 1
- pass: reply check N4 turn 1
- pass: reply check N5 turn 2

## Measurement settings

- Workload: the 12 scripted scenarios (42 turns) from `wildlife.app.transcripts`, each repeated 5 times on a fresh seeded SQLite database.
- Batch size 1 (one message per request). No quantization: the encoder, when it loads, runs in float32 on CPU through sentence-transformers / PyTorch.
- Timing: `time.perf_counter()` around `Pipeline.run_turn` (NLU, dialogue, domain with SQLite, reply). HTTP timing uses FastAPI's in-process TestClient, so it excludes network latency.

## Versions

- python: 3.12.14
- platform: Windows-11-10.0.26300-SP0
- processor: AMD64 Family 26 Model 104 Stepping 0, AuthenticAMD
- fastapi: 0.165.2
- pydantic: 2.14.4
- numpy: 2.5.5
- sentence_transformers: not loaded (ImportError)
- torch: not loaded (ImportError)
- sqlite: 3.53.1
- encoder model: sentence-transformers/all-MiniLM-L6-v2, threshold 0.4

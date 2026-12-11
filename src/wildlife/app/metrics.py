"""Measure the Phase I objectives O1 to O6 and write a repeatable report.

    python -m wildlife.app.metrics                  # rules + encoder (if it loads)
    python -m wildlife.app.metrics --rules-only     # no model download
    python -m wildlife.app.metrics --repeats 10

Every scenario in ``wildlife.app.transcripts.SCENARIOS`` (UC1 to UC6, N1 to N6)
is replayed ``--repeats`` times, each time on a fresh synthetic database, through
``Pipeline.run_turn``: the same code path as ``POST /chat``. The HTTP round
trip is timed separately with FastAPI's in-process test client.

Objectives (docs/problem_definition.md, section 9) and how each is measured:

O1  release safety     recommendations or approvals made while a check is open
O2  honest status      replies with more "Succeeded:"/"Simulated:" claims than
                       the backend returned results with that status
O3  intent accuracy    wildlife.nlu.evaluate on tests/data/nlu_eval.json
O4  context retention  probes: a later turn must not ask again for something
                       given earlier (species, weight, animal)
O5  task completion    per-turn action statuses equal the expected ones
O6  response time      median and 95th percentile per turn, in milliseconds
"""
from __future__ import annotations

import argparse
import json
import logging
import platform
import statistics
import sys
import tempfile
import time
from datetime import date, datetime
from pathlib import Path

from wildlife.app.pipeline import build_app_context
from wildlife.app.transcripts import SCENARIOS
from wildlife.contracts import ActionStatus
from wildlife.nlu import evaluate as nlu_evaluate
from wildlife.nlu.parser import Parser, build_parser

S, P, F, M = "succeeded", "pending_approval", "failed", "simulated"
_UC1 = [[], [], [], [(S, "intake_registered")]]
_UC2 = _UC1 + [[(S, "weight_recorded")], [(S, "test_recorded")]]

# Expected action statuses for every turn, from the use-case table (section 11).
EXPECTED: dict[str, list[list[tuple[str, str]]]] = {
    "UC1": _UC1,
    "UC2": _UC2,
    "UC3": _UC2 + [[]],
    "UC4": _UC2 + [[(F, "release_blocked")]],
    "UC5": [[(F, "role_not_permitted")], [(S, "clearance_recorded")]],
    "UC6": [[(S, "clearance_recorded")], [(P, "recommendation_created")],
            [(S, "approval_recorded"), (M, "release_simulated")]],
    "N1": [[]],
    "N2": [[(F, "invalid_weight")], [(S, "weight_recorded")]],
    "N3": [[], [], [(S, "note_recorded")]],
    "N4": [[]],
    "N5": [[(F, "storage_unavailable")], []],
    "N6": [[(S, "clearance_recorded")], [(P, "recommendation_created")],
           [(S, "test_recorded"), (S, "clearance_invalidated"), (S, "recommendation_withdrawn")],
           [(F, "no_pending_recommendation")]],
}

# Read-only turns are checked by their reply: (scenario, turn index, required text).
REPLY_CHECKS = [
    ("UC3", 6, "is not ready"),
    ("N1", 0, "BRD-9999"),
    ("N3", 0, "Which animal"),
    ("N4", 0, "veterinarian"),
    ("N5", 1, "History of BRD-0006"),
]

# O4 probes: (scenario, turn index, text that must NOT appear, what was given earlier).
CONTEXT_PROBES = [
    ("UC1", 1, "What species", "species from turn 1"),
    ("UC1", 1, "weigh at intake", "intake weight from turn 1"),
    ("UC1", 2, "On what date", "intake date from turn 2"),
    ("UC1", 3, "Why was it rescued", "reason from turn 3"),
    ("UC2", 5, "Which animal", '"it" = BRD-0007 from turn 5'),
    ("UC3", 6, "Which animal", '"the owl" = the only owl'),
    ("UC6", 2, "Which animal", '"it" = MAM-0003 from turn 2'),
    ("N2", 1, "Which animal", "BRD-0006 from the rejected turn"),
    ("N3", 2, "Which animal", "TRT-0002 chosen in turn 2"),
    ("N6", 3, "Which animal", '"it" = MAM-0003 from turn 3'),
]

STATUS_WORD = {ActionStatus.SUCCEEDED: "Succeeded:", ActionStatus.SIMULATED: "Simulated:"}


def _percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))]


def run_scenarios(parser: Parser, repeats: int, workdir: Path) -> dict:
    today = date.today()
    timings: list[float] = []
    o1_violations, o2_false_claims, turns_total, actions_total = [], [], 0, 0
    completion: dict[str, bool] = {}
    reply_ok: dict[str, bool] = {}
    probe_ok: dict[str, bool] = {}

    for run in range(repeats):
        for name, _title, turns in SCENARIOS:
            db = str(workdir / f"{name}_{run}.db")
            normal = build_app_context(db_path=db, parser=parser, read_only=False, seed_data=True, today=today)
            locked = build_app_context(db_path=db, parser=parser, read_only=True, today=today)
            actual: list[list[tuple[str, str]]] = []
            replies: list[str] = []
            for turn in turns:
                role, message = turn[0], turn[1]
                context = locked if "readonly" in turn else normal
                start = time.perf_counter()
                result = context.pipeline.run_turn(f"metrics-{name}-{run}", role, message, today)
                timings.append((time.perf_counter() - start) * 1000)
                turns_total += 1
                actions_total += len(result.results)
                actual.append([(r.status.value, r.code) for r in result.results])
                replies.append(result.reply)

                # O1: a recommendation or approval must only exist for a ready animal.
                for r in result.results:
                    if r.code in ("recommendation_created", "approval_recorded"):
                        animal_id = r.data["animal_id"]
                        if not normal.domain.evaluate_readiness(animal_id, today).ready:
                            o1_violations.append(f"{name}: {r.code} for {animal_id}")
                # O2: never more success claims in the reply than successful results.
                for status, word in STATUS_WORD.items():
                    claimed = result.reply.count(word)
                    real = sum(r.status == status for r in result.results)
                    if claimed > real:
                        o2_false_claims.append(f"{name}: {message!r} claims {word} {claimed}x, real {real}")

            completion[name] = completion.get(name, True) and actual == EXPECTED[name]
            for scenario, index, text in REPLY_CHECKS:
                if scenario == name:
                    key = f"{scenario} turn {index + 1}"
                    reply_ok[key] = reply_ok.get(key, True) and text in replies[index]
            for scenario, index, text, given in CONTEXT_PROBES:
                if scenario == name:
                    key = f"{scenario} turn {index + 1}: {given}"
                    probe_ok[key] = probe_ok.get(key, True) and text not in replies[index]

    return {
        "turns_timed": turns_total,
        "actions": actions_total,
        "O1": {"violations": o1_violations, "count": len(o1_violations), "target": 0},
        "O2": {"false_claims": o2_false_claims, "count": len(o2_false_claims), "target": 0},
        "O4": {"probes": probe_ok, "passed": sum(probe_ok.values()), "total": len(probe_ok),
               "rate": round(sum(probe_ok.values()) / len(probe_ok), 4), "target": 1.0},
        "O5": {"scenarios": completion, "reply_checks": reply_ok,
               "passed": sum(completion.values()), "total": len(completion),
               "use_cases_passed": sum(v for k, v in completion.items() if k.startswith("UC")),
               "target": "all of UC1 to UC6"},
        "O6_pipeline_ms": {
            "median": round(statistics.median(timings), 2),
            "p95": round(_percentile(timings, 0.95), 2),
            "max": round(max(timings), 2),
            "samples": len(timings),
            "target_median_ms": 3000,
        },
    }


def http_latency(parser: Parser, repeats: int, workdir: Path) -> dict:
    """Round trip of POST /chat through FastAPI (in-process, no network)."""
    from fastapi.testclient import TestClient

    from wildlife.app.api import create_app

    context = build_app_context(db_path=str(workdir / "http.db"), parser=parser, seed_data=True,
                                read_only=False, today=date.today())
    messages = [("caretaker", "Is MAM-0003 ready?"), ("caretaker", "It weighs 146 g."),
                ("caretaker", "Show history of TRT-0002."), ("coordinator", "Recommend BRD-0006 for release.")]
    timings = []
    with TestClient(create_app(context)) as client:
        for run in range(repeats):
            for role, message in messages:
                start = time.perf_counter()
                response = client.post("/chat", json={"session_id": f"h{run}", "role": role, "message": message})
                timings.append((time.perf_counter() - start) * 1000)
                assert response.status_code == 200
    return {"median": round(statistics.median(timings), 2), "p95": round(_percentile(timings, 0.95), 2),
            "max": round(max(timings), 2), "samples": len(timings)}


def versions() -> dict:
    info = {"python": platform.python_version(), "platform": platform.platform(),
            "processor": platform.processor() or platform.machine()}
    for module in ("fastapi", "pydantic", "numpy", "sentence_transformers", "torch"):
        try:
            info[module] = __import__(module).__version__
        except Exception as exc:  # torch can be blocked by OS policy; report, do not crash
            info[module] = f"not loaded ({type(exc).__name__})"
    import sqlite3
    info["sqlite"] = sqlite3.sqlite_version
    return info


def to_markdown(report: dict) -> str:
    s, o3, enc = report["scenarios"], report["O3"], report["settings"]["encoder"]
    ok = lambda passed: "met" if passed else "NOT met"  # noqa: E731
    lines = [
        "# Phase I metrics (objectives O1 to O6)", "",
        f"Run at {report['run_at']} with `python -m wildlife.app.metrics"
        f"{' --rules-only' if report['settings']['rules_only'] else ''} --repeats {report['settings']['repeats']}`.",
        f"Encoder: {'used, ' + enc['model'] if enc['available'] else 'not used'}"
        f"{'' if enc['available'] or not enc.get('error') else ' (' + enc['error'][:90] + '...)'}.", "",
        "| ID | Objective | Target | Result | Status |", "|---|---|---|---|---|",
        f"| O1 | Release recommendations or approvals while a check is open | 0 | {s['O1']['count']} "
        f"| {ok(s['O1']['count'] == 0)} |",
        f"| O2 | Replies claiming success that did not happen | 0 | {s['O2']['count']} "
        f"in {s['turns_timed']} turns | {ok(s['O2']['count'] == 0)} |",
        f"| O3 | Intent accuracy, {o3['total']} labelled utterances | >= 90% | {o3['accuracy']:.1%} "
        f"({o3['correct']}/{o3['total']}) | {ok(o3['accuracy'] >= 0.9)} |",
        f"| O4 | Earlier information reused without asking again | 100% | {s['O4']['rate']:.0%} "
        f"({s['O4']['passed']}/{s['O4']['total']} probes) | {ok(s['O4']['rate'] == 1)} |",
        f"| O5 | Scenarios ending with the expected statuses | UC1-UC6 | {s['O5']['use_cases_passed']}/6 use cases, "
        f"{s['O5']['passed']}/{s['O5']['total']} scenarios | {ok(s['O5']['use_cases_passed'] == 6)} |",
        f"| O6 | Median response time per turn (pipeline) | < 3000 ms | {s['O6_pipeline_ms']['median']} ms "
        f"(p95 {s['O6_pipeline_ms']['p95']} ms, n={s['O6_pipeline_ms']['samples']}) "
        f"| {ok(s['O6_pipeline_ms']['median'] < 3000)} |",
        f"| O6 | Median POST /chat round trip | < 3000 ms | {report['http_ms']['median']} ms "
        f"(p95 {report['http_ms']['p95']} ms, n={report['http_ms']['samples']}) "
        f"| {ok(report['http_ms']['median'] < 3000)} |",
        *([] if enc["available"] else [
            "", "O3 note: without the encoder only the rule layer runs, so the paraphrase utterances "
            "(which have no keyword) are not recognised. See `evidence/nlu/nlu_eval_rules_encoder.json` "
            "for the run with the encoder, and repeat this run where the encoder loads.",
        ]),
        "", "## O3 by utterance kind", "",
        *[f"- {kind or 'all'}: {c['correct']}/{c['total']}" for kind, c in o3["by_kind"].items()],
        "", "## O4 probes", "", *[f"- {'pass' if v else 'FAIL'}: {k}" for k, v in s["O4"]["probes"].items()],
        "", "## O5 scenarios", "",
        *[f"- {'pass' if v else 'FAIL'}: {k}" for k, v in s["O5"]["scenarios"].items()],
        *[f"- {'pass' if v else 'FAIL'}: reply check {k}" for k, v in s["O5"]["reply_checks"].items()],
        "", "## Measurement settings", "",
        f"- Workload: the {len(SCENARIOS)} scripted scenarios ({sum(len(t) for _, _, t in SCENARIOS)} turns) "
        f"from `wildlife.app.transcripts`, each repeated {report['settings']['repeats']} times on a fresh seeded SQLite database.",
        "- Batch size 1 (one message per request). No quantization: the encoder, when it loads, runs "
        "in float32 on CPU through sentence-transformers / PyTorch.",
        "- Timing: `time.perf_counter()` around `Pipeline.run_turn` (NLU, dialogue, domain with SQLite, reply). "
        "HTTP timing uses FastAPI's in-process TestClient, so it excludes network latency.",
        "", "## Versions", "", *[f"- {k}: {v}" for k, v in report["settings"]["versions"].items()],
        f"- encoder model: {enc['model']}, threshold {enc['threshold']}", "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Measure objectives O1 to O6.")
    ap.add_argument("--rules-only", action="store_true", help="disable the encoder fallback")
    ap.add_argument("--repeats", type=int, default=5, help="replays of every scenario")
    ap.add_argument("--out", default="evidence/metrics", help="folder for metrics.json and metrics.md")
    args = ap.parse_args(argv)

    # Per-turn logs and the expected N5 errors (writes to a read-only database)
    # would hide the report; every outcome is recorded in metrics.json instead.
    logging.disable(logging.CRITICAL)
    parser = build_parser(use_encoder=not args.rules_only)
    rows = json.loads(Path("tests/data/nlu_eval.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as workdir:
        scenarios = run_scenarios(parser, args.repeats, Path(workdir))
        http = http_latency(parser, args.repeats, Path(workdir))
    o3 = nlu_evaluate.evaluate(rows, parser)

    report = {
        "run_at": datetime.now().isoformat(timespec="seconds"),
        "settings": {"rules_only": args.rules_only, "repeats": args.repeats,
                     "encoder": parser.encoder_status(), "versions": versions()},
        "scenarios": scenarios,
        "http_ms": http,
        "O3": {k: o3[k] for k in ("total", "correct", "accuracy", "by_kind", "sources", "mistakes")},
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    markdown = to_markdown(report)
    (out / "metrics.md").write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    sys.exit(main())

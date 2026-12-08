"""Measure intent accuracy (objective O3) and write a repeatable report.

    python -m wildlife.nlu.evaluate --data tests/data/nlu_eval.json --rules-only
    python -m wildlife.nlu.evaluate --data tests/data/nlu_eval.json

The report records the configuration (model, threshold, library versions) so
the run can be repeated. Run it twice to check the numbers do not change.
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

from wildlife.nlu.parser import Parser, build_parser

FIXED_TODAY = date(2026, 12, 7)  # fixed so date-dependent output is repeatable


def evaluate(rows: list[dict], parser: Parser, repeats: int = 1) -> dict:
    results = []
    timings: list[float] = []
    for row in rows:
        start = time.perf_counter()
        for _ in range(repeats):
            parsed = parser.parse(row["text"], FIXED_TODAY)
        timings.append((time.perf_counter() - start) / repeats)
        results.append(
            {
                "text": row["text"],
                "expected": row["intent"],
                "predicted": parsed.intent,
                "source": parsed.source,
                "confidence": parsed.confidence,
                "kind": row.get("kind", ""),
                "correct": parsed.intent == row["intent"],
            }
        )

    total = len(results)
    correct = sum(r["correct"] for r in results)
    per_intent: dict[str, Counter] = defaultdict(Counter)
    per_kind: dict[str, Counter] = defaultdict(Counter)
    for r in results:
        per_intent[r["expected"]]["total"] += 1
        per_intent[r["expected"]]["correct"] += r["correct"]
        per_kind[r["kind"]]["total"] += 1
        per_kind[r["kind"]]["correct"] += r["correct"]

    timings_sorted = sorted(timings)
    return {
        "total": total,
        "correct": correct,
        "accuracy": round(correct / total, 4) if total else 0.0,
        "by_intent": {k: dict(v) for k, v in sorted(per_intent.items())},
        "by_kind": {k: dict(v) for k, v in sorted(per_kind.items())},
        "sources": dict(Counter(r["source"] for r in results)),
        "median_parse_ms": round(1000 * timings_sorted[len(timings_sorted) // 2], 3) if timings else 0.0,
        "mistakes": [r for r in results if not r["correct"]],
    }


def environment(parser: Parser) -> dict:
    info = {"python": platform.python_version(), "platform": platform.platform()}
    try:
        import numpy, sentence_transformers, torch

        info.update(
            numpy=numpy.__version__,
            sentence_transformers=sentence_transformers.__version__,
            torch=torch.__version__,
        )
    except ImportError:
        pass
    info["encoder"] = parser.encoder_status()
    return info


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", required=True, help="JSON list of {text, intent, kind}")
    ap.add_argument("--rules-only", action="store_true", help="disable the encoder fallback")
    ap.add_argument("--repeats", type=int, default=1, help="parses per message when timing")
    ap.add_argument("--out", help="write the JSON report here (default: evidence/nlu/)")
    args = ap.parse_args(argv)

    rows = json.loads(Path(args.data).read_text(encoding="utf-8"))
    parser = build_parser(use_encoder=not args.rules_only)
    report = evaluate(rows, parser, args.repeats)
    report["data"] = args.data
    report["rules_only"] = args.rules_only
    report["environment"] = environment(parser)
    report["run_at"] = datetime.now().isoformat(timespec="seconds")

    name = f"{Path(args.data).stem}_{'rules' if args.rules_only else 'rules_encoder'}.json"
    out = Path(args.out) if args.out else Path("evidence/nlu") / name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"{report['correct']}/{report['total']} correct  accuracy={report['accuracy']:.1%}  -> {out}")
    for kind, c in report["by_kind"].items():
        print(f"  {kind or 'all':<11} {c['correct']}/{c['total']}")
    for m in report["mistakes"]:
        print(f"  MISS [{m['source']}] {m['text']!r}: expected {m['expected']}, got {m['predicted']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

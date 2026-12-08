"""Choose the encoder threshold on the DEV set (never on the evaluation set).

    python -m wildlife.nlu.tune --data tests/data/nlu_dev.json

Prints accuracy for each threshold, split into messages the encoder had to
handle and messages that should stay "unknown"/"out of scope".
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from wildlife.nlu.evaluate import FIXED_TODAY
from wildlife.nlu.intent_encoder import IntentEncoder
from wildlife.nlu.parser import Parser


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default="evidence/nlu/threshold_sweep.json")
    args = ap.parse_args()

    rows = json.loads(Path(args.data).read_text(encoding="utf-8"))
    encoder = IntentEncoder()
    parser = Parser(encoder_factory=lambda: encoder)

    sweep = []
    for step in range(30, 81, 5):
        encoder.threshold = step / 100
        results = [(r, parser.parse(r["text"], FIXED_TODAY)) for r in rows]
        needs_encoder = [(r, p) for r, p in results if r["kind"] == "paraphrase" or r["intent"] == "unknown"]
        sweep.append(
            {
                "threshold": encoder.threshold,
                "accuracy_all": round(sum(p.intent == r["intent"] for r, p in results) / len(results), 4),
                "correct_on_encoder_cases": sum(p.intent == r["intent"] for r, p in needs_encoder),
                "encoder_cases": len(needs_encoder),
                "wrongly_accepted": sum(
                    p.source == "encoder" and p.intent != r["intent"] for r, p in results
                ),
            }
        )
        s = sweep[-1]
        print(f"threshold {s['threshold']:.2f}  all={s['accuracy_all']:.1%}  "
              f"encoder cases {s['correct_on_encoder_cases']}/{s['encoder_cases']}  "
              f"wrongly accepted={s['wrongly_accepted']}")
    Path(args.out).write_text(json.dumps(sweep, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

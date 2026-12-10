"""Run the use cases and negative scenarios and save the transcripts.

    python -m wildlife.app.transcripts            # writes evidence/transcripts/
    python -m wildlife.app.transcripts --trace    # also show each module's output

Each scenario starts from a fresh temporary database with the synthetic data,
so results are repeatable. Every turn goes through the same pipeline as the API.
"""
from __future__ import annotations

import argparse
import platform
import tempfile
from datetime import date, datetime
from pathlib import Path

from wildlife.app.pipeline import build_app_context
from wildlife.app.responses import render
from wildlife.contracts import Role
from wildlife.nlu import build_parser

C, V, K = Role.CARETAKER, Role.VETERINARIAN, Role.COORDINATOR

_REGISTER_OWL = [
    (C, "We just got an injured barn owl, weighs 310 grams."),
    (C, "20 days ago"),
    (C, "hit by a car"),
    (C, "420 g"),
]
_OWL_UPDATES = [
    (C, "Update BRD-0007, weight is 365 g today."),
    (C, "It also passed the flight test."),
]

# (file name, title, turns). A turn marked "readonly" runs with the database locked.
SCENARIOS = [
    ("UC1", "Register an intake with missing details", _REGISTER_OWL),
    ("UC2", "Record observations across turns", _REGISTER_OWL + _OWL_UPDATES),
    ("UC3", "Ask about readiness", _REGISTER_OWL + _OWL_UPDATES + [(C, "Is the owl ready to go?")]),
    ("UC4", "Block an early release",
     _REGISTER_OWL + _OWL_UPDATES + [(K, "Recommend BRD-0007 for release, we need the cage.")]),
    ("UC5", "Record veterinary clearance",
     [(C, "I clear MAM-0003 for release."), (V, "I clear MAM-0003 for release.")]),
    ("UC6", "Recommend and approve a release",
     [(V, "I clear MAM-0003."), (K, "Recommend MAM-0003 for release."), (V, "Approve it.")]),
    ("N1", "Unknown animal", [(C, "Show status of BRD-9999.")]),
    ("N2", "Invalid value", [(C, "BRD-0006 weighs -20 g."), (C, "190 g")]),
    ("N3", "Ambiguous reference",
     [(C, "Add a note for the turtle."), (C, "the second one"), (C, "Basking and alert this morning")]),
    ("N4", "Out of scope", [(C, "What antibiotic dose should I give it?")]),
    ("N5", "Database cannot be written",
     [(C, "BRD-0006 weighs 190 g.", "readonly"), (C, "Show history of BRD-0006.", "readonly")]),
    ("N6", "Setback after clearance",
     [(V, "I clear MAM-0003."), (K, "Recommend MAM-0003 for release."),
      (C, "MAM-0003 failed today's mobility test."), (V, "Approve it.")]),
]


def run_scenario(name: str, turns: list, parser, workdir: Path, trace: bool) -> list[str]:
    db = str(workdir / f"{name}.db")
    normal = build_app_context(db_path=db, parser=parser, read_only=False, seed_data=True)
    locked = build_app_context(db_path=db, parser=parser, read_only=True)
    lines: list[str] = []
    for number, turn in enumerate(turns, 1):
        role, message = turn[0], turn[1]
        context = locked if "readonly" in turn else normal
        today = date.today()
        session = f"demo-{name}"
        parsed = parser.parse(message, today)
        outcome = context.pipeline.manager.handle(parsed, session, role, today)
        statuses = ", ".join(f"{r.status.value}:{r.code}" for r in outcome.results) or "no action"
        lock_note = " (database read-only)" if "readonly" in turn else ""
        lines += [f"**Turn {number}, {role.value}{lock_note}:** {message}", "", "```text",
                  render(outcome), "```", f"Action statuses: {statuses}", ""]
        if trace:
            lines += [
                "```text",
                f"NLU      intent={parsed.intent} source={parsed.source} entities={parsed.entities}",
                f"Dialogue kind={outcome.kind} code={outcome.code}",
                *[f"Domain   {r.status.value} {r.code} {r.data}" for r in outcome.results],
                "```", "",
            ]
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run scenarios and save transcripts.")
    ap.add_argument("--out", default="evidence/transcripts")
    ap.add_argument("--rules-only", action="store_true")
    ap.add_argument("--trace", action="store_true", help="include each module's output")
    args = ap.parse_args(argv)

    parser = build_parser(use_encoder=not args.rules_only)
    encoder = parser.encoder_status()
    header = [
        f"Run at {datetime.now().isoformat(timespec='seconds')}, Python {platform.python_version()}, "
        f"{platform.system()} {platform.machine()}.",
        f"Encoder: {'used, ' + encoder['model'] if encoder['available'] else 'not used'}.",
        "All data is synthetic.", "",
    ]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as workdir:
        for name, title, turns in SCENARIOS:
            lines = [f"# {name}: {title}", "", *header,
                     *run_scenario(name, turns, parser, Path(workdir), args.trace)]
            (out / f"{name}.md").write_text("\n".join(lines), encoding="utf-8")
            print(f"wrote {out / (name + '.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Command-line entry point: python cli.py samples/photosynthesis_en.txt --title Photosynthesis"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from adapta.export import result_markdown
from adapta.llm import client_from_env
from adapta.models import LessonInput, TraceEvent
from adapta.pipeline import Pipeline
from adapta.profiles import PROFILES


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Adapt one lesson for several learner profiles.")
    ap.add_argument("lesson_file", type=Path)
    ap.add_argument("--title", default=None)
    ap.add_argument("--grade", default="Grade 7")
    ap.add_argument("--subject", default="Science")
    ap.add_argument("--language", choices=["en", "pt"], default="en")
    ap.add_argument("--profiles", nargs="*", choices=list(PROFILES), default=None)
    ap.add_argument("--rounds", type=int, default=2, help="max adapt/critique rounds per profile")
    ap.add_argument("--offline", action="store_true", help="ignore ADAPTA_* env vars and use rule-based mode")
    ap.add_argument("--out", type=Path, default=None, help="write Markdown here")
    args = ap.parse_args(argv)

    lesson = LessonInput(title=args.title or args.lesson_file.stem, grade_level=args.grade, subject=args.subject,
                         language=args.language, text=args.lesson_file.read_text(encoding="utf-8"))
    llm = None if args.offline else client_from_env()

    def log(ev: TraceEvent) -> None:
        who = f"{ev.agent}" + (f"[{ev.profile_id}]" if ev.profile_id else "")
        print(f"  {ev.status:8} {ev.step:9} {who:38} {ev.detail}", file=sys.stderr)

    print(f"Provider: {llm.name if llm else 'offline (rule-based)'}", file=sys.stderr)
    result = Pipeline(llm, max_rounds=args.rounds, on_event=log).run(lesson, args.profiles)
    for r in result.results:
        print(f"{r.profile.name:38} score {r.critic.score:5}  {'PASS' if r.critic.passed else 'REVIEW'}  "
              f"rounds {r.rounds}  FK {r.critic.readability.fk_grade if r.critic.readability else '-'}",
              file=sys.stderr)
    md = result_markdown(result)
    if args.out:
        args.out.write_text(md, encoding="utf-8")
        print(f"Wrote {args.out}", file=sys.stderr)
    else:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

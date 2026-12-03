"""Export adaptations as Markdown or a printable .docx handout."""
from __future__ import annotations

import io
import re

from .models import PipelineResult, ProfileResult


def profile_markdown(lesson_title: str, r: ProfileResult) -> str:
    a = r.adaptation
    out = [f"# {lesson_title}: {r.profile.name}", "", a.adapted_text, ""]
    if a.glossary:
        out += ["## Glossary", *[f"- **{v.term}**: {v.definition}" for v in a.glossary], ""]
    if a.scaffolds:
        out += ["## Supports", *[f"- {s}" for s in a.scaffolds], ""]
    if a.check_for_understanding:
        out += ["## Check for understanding", *[f"{i+1}. {q}" for i, q in enumerate(a.check_for_understanding)], ""]
    if a.teacher_notes:
        out += ["---", f"*Teacher notes: {a.teacher_notes}*"]
    return "\n".join(out)


def result_markdown(result: PipelineResult) -> str:
    return "\n\n\\newpage\n\n".join(profile_markdown(result.lesson.title, r) for r in result.results)


def _add_runs(paragraph, text: str) -> None:
    for part in re.split(r"(\*\*[^*]+\*\*)", text):
        if part.startswith("**") and part.endswith("**"):
            paragraph.add_run(part[2:-2]).bold = True
        elif part:
            paragraph.add_run(part)


def result_docx(result: PipelineResult) -> bytes:
    from docx import Document  # optional dependency, imported lazily

    doc = Document()
    for i, r in enumerate(result.results):
        if i:
            doc.add_page_break()
        for line in profile_markdown(result.lesson.title, r).splitlines():
            s = line.strip()
            if not s or s == "---":
                continue
            if s.startswith("# "):
                doc.add_heading(s[2:], level=1)
            elif s.startswith("## ") or s.startswith("### "):
                doc.add_heading(s.lstrip("# "), level=2)
            elif s.startswith("- "):
                _add_runs(doc.add_paragraph(style="List Bullet"), s[2:])
            elif re.match(r"^\d+\.\s", s):
                _add_runs(doc.add_paragraph(style="List Number"), re.sub(r"^\d+\.\s", "", s))
            else:
                _add_runs(doc.add_paragraph(), s.lstrip("> ").strip("*") if s.startswith(("> ", "*Teacher")) else s)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()

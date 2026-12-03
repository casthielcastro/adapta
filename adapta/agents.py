"""The three agents: Analyst, Adapter and Critic.

Each agent asks the LLM for strict JSON, validates it against a Pydantic
schema, gives the model one chance to repair invalid output, and falls back to
a transparent rule-based implementation if the provider still fails.
"""
from __future__ import annotations

import json
import time
from typing import Callable, TypeVar

from pydantic import BaseModel, ValidationError, field_validator

from . import heuristics
from .llm import LLMClient, LLMError
from .models import _str_list
from .models import (Adaptation, CriticReport, LearnerProfile, LessonAnalysis, LessonInput,
                     TraceEvent)
from .tools import concept_coverage, long_sentences, novel_terms, readability

T = TypeVar("T", bound=BaseModel)
Emit = Callable[[TraceEvent], None]

LANG = {"en": "English", "pt": "Brazilian Portuguese"}

ANALYST_SYSTEM = """You are an instructional designer. Read a lesson and extract what every
adapted version MUST preserve. Reply with ONLY a JSON object with keys:
"learning_objectives" (1-6 short measurable statements, starting with a verb),
"key_concepts" (1-12 short noun phrases that appear in the lesson),
"vocabulary" (list of {"term","definition"}, max 15, student-friendly definitions),
"summary" (2 sentences). All list items are plain strings except vocabulary items.
Example shape: {"learning_objectives": ["Explain ..."], "key_concepts": ["..."],
"vocabulary": [{"term": "...", "definition": "..."}], "summary": "..."}
Write values in {lang}. Do not invent facts that are not in the lesson."""

ADAPTER_SYSTEM = """You adapt lessons for specific learners using Universal Design for Learning.
Keep every learning objective and key concept; change only HOW the content is presented.
Never add facts that are not in the original lesson. "adapted_text" is ONLY the student-facing lesson
body in Markdown: do not repeat the objectives, strategies, scaffolds, glossary or questions inside it,
because they have their own fields.
Reply with ONLY a JSON object with keys: "adapted_text", "scaffolds" (list of strings),
"glossary" (list of {"term","definition"}), "check_for_understanding" (2-4 questions),
"teacher_notes" (one short paragraph). Write values in {lang}."""

CRITIC_SYSTEM = """You are a strict reviewer of adapted lessons. Compare the adaptation with the
learning objectives. Reply with ONLY a JSON object with keys:
"objectives_preserved" (list of booleans, one per objective, same order),
"issues" (list of concrete, actionable problems; empty if none). Be concise."""


class _CriticLLM(BaseModel):
    objectives_preserved: list[bool] = []
    issues: list[str] = []

    _issues = field_validator("issues", mode="before")(_str_list)


def _call_validated(llm: LLMClient, system: str, user: str, model: type[T],
                    emit: Emit, agent: str, profile_id: str | None) -> T:
    """Call the LLM and validate; on schema errors ask once for a repair."""
    data = llm.complete_json(system, user)
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        emit(TraceEvent(step="validate", agent=agent, profile_id=profile_id, status="retry",
                        detail=f"schema error, asking model to repair: {exc.error_count()} issue(s)"))
        repair = (f"{user}\n\nYour previous reply was invalid:\n{json.dumps(data)[:2000]}\n"
                  f"Validation errors:\n{exc}\nReturn a corrected JSON object only.")
        return model.model_validate(llm.complete_json(system, repair, temperature=0.0))


class Analyst:
    name = "Analyst"

    def __init__(self, llm: LLMClient | None):
        self.llm = llm

    def run(self, lesson: LessonInput, emit: Emit) -> LessonAnalysis:
        t0 = time.perf_counter()
        if self.llm:
            user = (f"Title: {lesson.title}\nSubject: {lesson.subject}\nGrade: {lesson.grade_level}\n\n"
                    f"Lesson:\n{lesson.text}")
            try:
                out = _call_validated(self.llm, ANALYST_SYSTEM.replace("{lang}", LANG[lesson.language]),
                                      user, LessonAnalysis, emit, self.name, None)
                emit(TraceEvent(step="analyze", agent=self.name, detail=f"{len(out.learning_objectives)} objectives, "
                                f"{len(out.key_concepts)} concepts", ms=_ms(t0)))
                return out
            except (LLMError, ValidationError) as exc:
                emit(TraceEvent(step="analyze", agent=self.name, status="fallback",
                                detail=f"LLM failed ({str(exc)[:120]}); using rule-based analysis"))
        out = heuristics.analyze(lesson)
        emit(TraceEvent(step="analyze", agent=self.name + " (rules)", detail=f"{len(out.key_concepts)} concepts",
                        ms=_ms(t0)))
        return out


class Adapter:
    name = "Adapter"

    def __init__(self, llm: LLMClient | None):
        self.llm = llm

    def run(self, lesson: LessonInput, analysis: LessonAnalysis, profile: LearnerProfile, emit: Emit,
            feedback: list[str] | None = None) -> Adaptation:
        t0 = time.perf_counter()
        step = "revise" if feedback else "adapt"
        if self.llm:
            user = (
                f"Learner profile: {profile.name}\n{profile.description}\n"
                f"Target reading level: about grade {profile.target_grade}; max {profile.max_sentence_words} words per sentence.\n"
                f"Strategies to apply:\n- " + "\n- ".join(profile.strategies) + "\n\n"
                f"Learning objectives (must be preserved):\n- " + "\n- ".join(analysis.learning_objectives) + "\n"
                f"Key concepts (must appear):\n- " + "\n- ".join(analysis.key_concepts) + "\n\n"
                f"Original lesson ({lesson.grade_level}, {lesson.subject}):\n{lesson.text}"
            )
            if feedback:
                user += "\n\nA reviewer found these problems in your last version. Fix all of them:\n- " + "\n- ".join(feedback)
            try:
                out = _call_validated(self.llm, ADAPTER_SYSTEM.replace("{lang}", LANG[lesson.language]), user,
                                      _AdapterLLM,
                                      emit, self.name, profile.id)
                result = Adaptation(**{**out.model_dump(), "profile_id": profile.id})
                emit(TraceEvent(step=step, agent=self.name, profile_id=profile.id, ms=_ms(t0),
                                detail=f"{len(result.adapted_text.split())} words"))
                return result
            except (LLMError, ValidationError) as exc:
                emit(TraceEvent(step=step, agent=self.name, profile_id=profile.id, status="fallback",
                                detail=f"LLM failed ({str(exc)[:120]}); using rule-based adaptation"))
        result = heuristics.adapt(lesson, analysis, profile, feedback)
        emit(TraceEvent(step=step, agent=self.name + " (rules)", profile_id=profile.id, ms=_ms(t0),
                        detail=f"{len(result.adapted_text.split())} words"))
        return result


class _AdapterLLM(Adaptation):
    profile_id: str = ""


class Critic:
    """Hybrid critic: deterministic metrics plus (optionally) an LLM judgement."""

    name = "Critic"
    pass_score = 70.0
    min_coverage = 0.8
    grade_tolerance = 4.0

    def __init__(self, llm: LLMClient | None):
        self.llm = llm

    def run(self, lesson: LessonInput, analysis: LessonAnalysis, profile: LearnerProfile,
            adaptation: Adaptation, emit: Emit) -> CriticReport:
        t0 = time.perf_counter()
        text = adaptation.adapted_text
        rd = readability(text, lesson.language)
        coverage, missing = concept_coverage(analysis.key_concepts, text)
        too_long = long_sentences(text, profile.max_sentence_words)
        issues: list[str] = []
        if missing:
            issues.append("Missing key concepts: " + ", ".join(missing))
        if too_long:
            issues.append(f"{len(too_long)} sentence(s) exceed {profile.max_sentence_words} words, e.g. "
                          f"\"{too_long[0][:90]}\"")
        if profile.id != "advanced" and rd.fk_grade > profile.target_grade + 2:
            issues.append(f"Reading level is grade {rd.fk_grade}; target is about {profile.target_grade}. "
                          "Use shorter, more common words.")
        new = novel_terms(lesson.text, text)
        if len(new) >= 3:
            issues.append("Terms not found in the original lesson (check no facts were added): " + ", ".join(new[:8]))
        if not adaptation.check_for_understanding:
            issues.append("Add at least two check-for-understanding questions.")

        preserved: list[bool] = []
        if self.llm:
            try:
                user = ("Learning objectives:\n" + "\n".join(f"{i+1}. {o}" for i, o in enumerate(analysis.learning_objectives))
                        + f"\n\nAdapted lesson for '{profile.name}':\n{text}")
                judged = _call_validated(self.llm, CRITIC_SYSTEM, user, _CriticLLM, emit, self.name, profile.id)
                preserved = judged.objectives_preserved[: len(analysis.learning_objectives)]
                issues.extend(judged.issues[:4])
            except (LLMError, ValidationError) as exc:
                emit(TraceEvent(step="critique", agent=self.name, profile_id=profile.id, status="fallback",
                                detail=f"LLM judge failed ({str(exc)[:100]}); metrics only"))

        # Score: coverage 45, sentence length 25, readability 20, objectives 10
        len_score = 1.0 if not too_long else max(0.0, 1 - len(too_long) / max(1, rd.sentences))
        if profile.id == "advanced":
            rd_score = 1.0
        else:
            rd_score = max(0.0, 1 - max(0.0, rd.fk_grade - profile.target_grade) / 6)
        obj_score = (sum(preserved) / len(preserved)) if preserved else coverage
        score = round(45 * coverage + 25 * len_score + 20 * rd_score + 10 * obj_score, 1)
        readable = profile.id == "advanced" or rd.fk_grade <= profile.target_grade + self.grade_tolerance
        passed = (score >= self.pass_score and coverage >= self.min_coverage and readable
                  and (not preserved or all(preserved)))
        report = CriticReport(objectives_preserved=preserved, concept_coverage=coverage, readability=rd,
                              issues=issues, score=score, passed=passed)
        emit(TraceEvent(step="critique", agent=self.name, profile_id=profile.id, ms=_ms(t0),
                        detail=f"score {score} ({'pass' if passed else 'revise'}), coverage {coverage:.0%}, "
                               f"FK grade {rd.fk_grade}"))
        return report


def _ms(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000)

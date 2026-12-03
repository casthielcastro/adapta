"""Typed data contracts shared by every agent.

Every LLM response is parsed into one of these Pydantic models, so a malformed
answer is caught at the boundary instead of leaking into the UI.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


def _to_str(v: Any) -> Any:
    """Small models often wrap strings in objects ({"objective": "..."}); unwrap them."""
    if isinstance(v, dict):
        for val in v.values():
            if isinstance(val, str) and val.strip():
                return val
    return v


def _str_list(v: Any) -> Any:
    if isinstance(v, str):
        return [v]
    if isinstance(v, list):
        return [_to_str(x) for x in v]
    return v


def _vocab_list(v: Any) -> Any:
    if not isinstance(v, list):
        return v
    out = []
    for x in v:
        if isinstance(x, str) and ":" in x:
            t, d = x.split(":", 1)
            out.append({"term": t.strip(), "definition": d.strip()})
        elif isinstance(x, dict) and not {"term", "definition"} <= x.keys():
            vals = [str(val) for val in x.values()]
            if len(vals) >= 2:
                out.append({"term": vals[0], "definition": vals[1]})
        else:
            out.append(x)
    return out


class LessonInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    grade_level: str = Field(default="Grade 7", max_length=50)
    subject: str = Field(default="Science", max_length=80)
    language: Literal["en", "pt"] = "en"
    text: str = Field(min_length=40, max_length=20_000)


class VocabularyItem(BaseModel):
    term: str
    definition: str


class LessonAnalysis(BaseModel):
    """Output of the Analyst agent: what must survive every adaptation."""

    learning_objectives: list[str] = Field(min_length=1, max_length=6)
    key_concepts: list[str] = Field(min_length=1, max_length=12)
    vocabulary: list[VocabularyItem] = Field(default_factory=list, max_length=15)
    summary: str = ""

    _lists = field_validator("learning_objectives", "key_concepts", mode="before")(_str_list)
    _vocab = field_validator("vocabulary", mode="before")(_vocab_list)
    _summary = field_validator("summary", mode="before")(_to_str)


class LearnerProfile(BaseModel):
    id: str
    name: str
    description: str
    target_grade: float = Field(description="Target Flesch-Kincaid grade for the adapted text")
    max_sentence_words: int
    strategies: list[str]
    udl_principles: list[str] = Field(default_factory=list)


class Adaptation(BaseModel):
    """Output of the Adapter agent for one learner profile."""

    profile_id: str
    adapted_text: str
    scaffolds: list[str] = Field(default_factory=list)
    glossary: list[VocabularyItem] = Field(default_factory=list)
    check_for_understanding: list[str] = Field(default_factory=list)
    teacher_notes: str = ""

    _lists = field_validator("scaffolds", "check_for_understanding", mode="before")(_str_list)
    _vocab = field_validator("glossary", mode="before")(_vocab_list)
    _notes = field_validator("teacher_notes", mode="before")(_to_str)


class ReadabilityReport(BaseModel):
    words: int
    sentences: int
    avg_sentence_words: float
    max_sentence_words: int
    flesch_reading_ease: float
    fk_grade: float


class CriticReport(BaseModel):
    """Output of the Critic agent, merged with deterministic tool checks."""

    objectives_preserved: list[bool] = Field(default_factory=list)
    concept_coverage: float = Field(ge=0.0, le=1.0, default=0.0)
    readability: ReadabilityReport | None = None
    issues: list[str] = Field(default_factory=list)
    score: float = Field(ge=0.0, le=100.0, default=0.0)
    passed: bool = False


class TraceEvent(BaseModel):
    step: str
    agent: str
    profile_id: str | None = None
    status: Literal["ok", "retry", "fallback", "error"] = "ok"
    detail: str = ""
    ms: int = 0


class ProfileResult(BaseModel):
    profile: LearnerProfile
    adaptation: Adaptation
    critic: CriticReport
    rounds: int


class PipelineResult(BaseModel):
    lesson: LessonInput
    analysis: LessonAnalysis
    results: list[ProfileResult]
    trace: list[TraceEvent]
    provider: str
    total_ms: int

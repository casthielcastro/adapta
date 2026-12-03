"""Built-in learner profiles.

The strategies are drawn from Universal Design for Learning (UDL, CAST) and
common classroom accommodation practice. They describe *instructional needs*,
not diagnoses: the teacher always decides which profile fits which student.
"""
from __future__ import annotations

from .models import LearnerProfile

PROFILES: dict[str, LearnerProfile] = {
    p.id: p
    for p in [
        LearnerProfile(
            id="reading_support",
            name="Reading support (e.g. dyslexia)",
            description="Students who decode slowly or tire quickly when reading long text.",
            target_grade=4.0,
            max_sentence_words=14,
            strategies=[
                "Short sentences, one idea per sentence",
                "Bold key terms and define them right away",
                "Bulleted structure instead of dense paragraphs",
                "Avoid idioms and passive voice",
            ],
            udl_principles=["Representation: customize the display of information",
                            "Representation: clarify vocabulary and symbols"],
        ),
        LearnerProfile(
            id="attention_support",
            name="Attention support (e.g. ADHD)",
            description="Students who benefit from chunked tasks, clear steps and frequent checkpoints.",
            target_grade=6.0,
            max_sentence_words=18,
            strategies=[
                "Chunk content into numbered steps of 3-5 minutes",
                "Start with a hook question",
                "Add a quick checkpoint after each chunk",
                "Make the goal of each chunk explicit",
            ],
            udl_principles=["Engagement: optimize relevance and authenticity",
                            "Action & Expression: support planning and strategy development"],
        ),
        LearnerProfile(
            id="language_learner",
            name="Language learner (ELL / non-native)",
            description="Students still learning the language of instruction.",
            target_grade=5.0,
            max_sentence_words=15,
            strategies=[
                "High-frequency words; keep subject terms but gloss them",
                "Sentence frames for answers",
                "Present tense, active voice",
                "Visual cues described in brackets, e.g. [diagram: ...]",
            ],
            udl_principles=["Representation: promote understanding across languages",
                            "Action & Expression: use multiple tools for construction"],
        ),
        LearnerProfile(
            id="advanced",
            name="Advanced / enrichment",
            description="Students ready for depth, transfer and open-ended challenge.",
            target_grade=9.0,
            max_sentence_words=30,
            strategies=[
                "Keep full content, add one extension question",
                "Connect to a real-world problem",
                "Ask for justification, not recall",
            ],
            udl_principles=["Engagement: heighten salience of goals and objectives",
                            "Engagement: vary demands to optimize challenge"],
        ),
    ]
}


def get_profiles(ids: list[str] | None = None) -> list[LearnerProfile]:
    if not ids:
        return list(PROFILES.values())
    unknown = [i for i in ids if i not in PROFILES]
    if unknown:
        raise KeyError(f"Unknown profile ids: {unknown}")
    return [PROFILES[i] for i in ids]

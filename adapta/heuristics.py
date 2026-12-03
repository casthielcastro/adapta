"""Rule-based fallbacks used when no LLM is configured or the LLM fails.

These are intentionally simple and transparent. They keep the app usable
offline (and in CI), and they are what the pipeline degrades to when a
provider is down, so a teacher never ends up with an empty screen.
"""
from __future__ import annotations

import re
from collections import Counter

from .models import Adaptation, LearnerProfile, LessonAnalysis, LessonInput, VocabularyItem
from .tools import split_sentences, words

STOP = set(
    """a an the and or but if then of to in on at for from by with without into onto over under
    is are was were be been being this that these those it its they them their there here as
    can could will would should may might must do does did not no so such than too very also
    which who whom whose what when where why how all any each every some many most more much
    our we you your he she his her i me my one two first second other another about between
    o a os as um uma de do da dos das em no na nos nas por para com sem que se e ou mas é são
    foi ser está estão isso isto esse essa este esta ele ela eles elas seu sua seus suas mais
    muito como quando onde também já não sim ao aos pelo pela pelos pelas entre sobre
    students student learn learning will use using used make makes made called""".split()
)

# (term, definition) patterns: "X is the ...", "Y (a ...)", "small openings called Z"
_DEF_IS = re.compile(r"(?:^|(?<=[.!?]\s))([A-ZÀ-Ý][\w\-]+(?: [\w\-]+){0,3}?)\s+(?:is|are|é|são)\s+((?:a|an|the|um|uma|o|a)\s+[^.]{8,160})\.", re.M)
_DEF_PAREN = re.compile(r"([A-Za-zÀ-ÿ][\w\-]{2,30})\s*\((?:or|ou)?\s*((?:a|an|the|um|uma)\s[^)]{4,80})\)")
_DEF_CALLED = re.compile(r"((?:[\w\-]+ ){1,3}?)(?:called|chamad[oa]s?)\s+([A-Za-zÀ-ÿ\-]{3,30})", re.I)

_SPLITTERS = re.compile(
    r",\s+(?=(?:and|but|so|which|because|e|mas|porque|o que)\b)|;\s+|:\s+(?=[A-Za-z])"
)
_OBJECTIVE = re.compile(r"\b(students will|objective|learn to|aprender|objetivo|alunos? (?:vão|irão|devem))\b", re.I)


def _content_words(text: str) -> list[str]:
    return [w.lower() for w in words(text) if len(w) > 3 and w.lower() not in STOP]


def analyze(lesson: LessonInput) -> LessonAnalysis:
    sents = split_sentences(lesson.text)
    objectives = [s for s in sents if _OBJECTIVE.search(s)]
    if not objectives:
        objectives = [f"Understand the main ideas of: {lesson.title}"]

    body_sents = [s for s in sents if not _OBJECTIVE.search(s)] or sents
    body = " ".join(body_sents)
    counts = Counter(_content_words(body))
    bigrams: Counter[str] = Counter()
    for sent in body_sents:
        toks = [w.lower() for w in words(sent)]
        for a, b in zip(toks, toks[1:]):
            if a not in STOP and b not in STOP and len(a) > 3 and len(b) > 3:
                bigrams[f"{a} {b}"] += 1
    title_terms = [w.lower() for w in words(lesson.title) if w.lower() not in STOP and len(w) > 3]
    candidates = title_terms + [b for b, n in bigrams.most_common(4) if n >= 2] + [w for w, _ in counts.most_common(20)]
    concepts: list[str] = []
    for term in candidates:
        if term in concepts or any(term in c.split() for c in concepts):
            continue
        concepts.append(term)
        if len(concepts) >= 6:
            break

    vocab: list[VocabularyItem] = []
    seen: set[str] = set()
    found: list[tuple[str, str]] = []
    found += [(m.group(1), m.group(2)) for m in _DEF_IS.finditer(lesson.text)]
    found += [(m.group(1), m.group(2)) for m in _DEF_PAREN.finditer(lesson.text)]
    found += [(m.group(2), m.group(1)) for m in _DEF_CALLED.finditer(lesson.text)]
    for term, definition in found:
        term, definition = term.strip(), definition.strip(" ,")
        definition = re.sub(r"^(?:inside|through|into|in|of|on|by|with|dentro de|através de|pelas?|pelos?)\s+", "",
                            definition, flags=re.I)
        if term.split()[0].lower() in {"the", "a", "an", "o", "a", "os", "as", "this", "it"}:
            continue
        if term.lower() in STOP or term.lower() in seen:
            continue
        seen.add(term.lower())
        vocab.append(VocabularyItem(term=term, definition=definition))
    summary = " ".join(sents[:2])[:400] if sents else lesson.title
    return LessonAnalysis(learning_objectives=objectives[:4], key_concepts=concepts or [lesson.title],
                          vocabulary=vocab[:10], summary=summary)


def simplify_sentence(sentence: str, max_words: int) -> list[str]:
    """Split a long sentence at clause boundaries until each piece fits."""
    sentence = re.sub(r"\s*\([^)]*\)", "", sentence).strip()
    if len(words(sentence)) <= max_words:
        return [sentence]
    pieces = [p.strip(" ,;") for p in _SPLITTERS.split(sentence) if p.strip(" ,;")]
    out = []
    for p in pieces:
        p = re.sub(r"^(?:and|but|so|e|mas)\s+", "", p, flags=re.I)
        p = re.sub(r"^which\b", "This", p, flags=re.I)
        p = re.sub(r"^because\b", "This is because", p, flags=re.I)
        p = p[0].upper() + p[1:] if p else p
        if not p.endswith((".", "!", "?")):
            p += "."
        out.append(p)  # still-long pieces are left intact; the Critic flags them
    return out


def _bold_terms(text: str, terms: list[str]) -> str:
    for t in sorted(set(terms), key=len, reverse=True):
        if len(t) < 3:
            continue
        text = re.sub(rf"(?<!\*)\b({re.escape(t)})\b(?!\*)", r"**\1**", text, count=1, flags=re.I)
    return text


def adapt(lesson: LessonInput, analysis: LessonAnalysis, profile: LearnerProfile,
          feedback: list[str] | None = None) -> Adaptation:
    pt = lesson.language == "pt"
    limit = profile.max_sentence_words
    if feedback:  # tighten on revision rounds
        limit = max(8, limit - 3)
    sents: list[str] = []
    for s in split_sentences(lesson.text):
        if _OBJECTIVE.search(s):
            continue
        sents.extend(simplify_sentence(s, limit))
    goal = ("**Objetivo de hoje:** " if pt else "**Today's goal:** ") + " ".join(analysis.learning_objectives)
    terms = analysis.key_concepts + [v.term for v in analysis.vocabulary]
    checks = [
        (f"Com suas palavras, o que é {c}?" if pt else f"In your own words, what is {c}?")
        for c in analysis.key_concepts[:3]
    ]
    scaffolds: list[str] = []

    if profile.id == "attention_support":
        hook = ("Pergunta para começar: " if pt else "Hook question: ") + (
            f"o que você já sabe sobre {lesson.title}?" if pt else f"What do you already know about {lesson.title}?")
        parts = [f"> {hook}"]
        for i in range(0, len(sents), 3):
            n = i // 3 + 1
            parts.append(f"### {'Parte' if pt else 'Step'} {n}\n" + "\n".join(f"- {s}" for s in sents[i : i + 3]))
            parts.append(f"✅ {'Checkpoint' if not pt else 'Pausa'}: " + (
                "explique esta parte para um colega em uma frase." if pt else "explain this step to a partner in one sentence."))
        body = "\n\n".join(parts)
        scaffolds = ["Timer: 3-5 minutes per step" if not pt else "Cronômetro: 3 a 5 minutos por parte",
                     "Checklist of steps on the board" if not pt else "Lista das partes no quadro"]
    elif profile.id == "advanced":
        body = " ".join(split_sentences(lesson.text))
        body += "\n\n**" + ("Desafio" if pt else "Extension") + ":** " + (
            f"Como {analysis.key_concepts[0]} se conecta a um problema real da sua comunidade? Justifique."
            if pt else f"How does {analysis.key_concepts[0]} connect to a real problem in your community? Justify your answer.")
        checks = [("Por que " if pt else "Why does ") + f"{c} " + ("é importante? Use evidências." if pt else "matter? Use evidence.")
                  for c in analysis.key_concepts[:2]]
        scaffolds = ["Open-ended research prompt" if not pt else "Pergunta aberta de pesquisa"]
    else:
        body = "\n".join(f"- {s}" for s in sents)
        if profile.id == "language_learner":
            scaffolds = (["Eu acho que ___ porque ___.", "Primeiro ___. Depois ___."] if pt
                         else ["I think ___ because ___.", "First ___. Then ___.", "___ is important because ___."])
        else:
            scaffolds = ["Read-aloud option", "Larger font and extra line spacing"] if not pt else [
                "Opção de leitura em voz alta", "Fonte maior e espaçamento extra"]

    body = goal + "\n\n" + _bold_terms(body, terms)
    return Adaptation(
        profile_id=profile.id,
        adapted_text=body,
        scaffolds=scaffolds,
        glossary=analysis.vocabulary[:8],
        check_for_understanding=checks,
        teacher_notes=("Gerado pelo modo offline baseado em regras; revise antes de usar." if pt
                       else "Generated by the rule-based offline mode; review before classroom use."),
    )

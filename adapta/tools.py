"""Deterministic tools the Critic uses to ground its judgement.

LLMs are unreliable at counting, so readability and concept coverage are
measured in plain Python and fed back to the agents as hard evidence.
"""
from __future__ import annotations

import re
import unicodedata

from .models import ReadabilityReport

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ']+")
_VOWELS = "aeiouyáàâãéêíóôõúü"


def _strip_markup(text: str) -> str:
    text = re.sub(r"[*_`#>|]", " ", text)
    text = re.sub(r"^\s*(?:[-•]|\d+[.)])\s+", "", text, flags=re.M)
    return text


def split_sentences(text: str) -> list[str]:
    clean = _strip_markup(text)
    parts = [p.strip() for p in _SENT_SPLIT.split(clean)]
    return [p for p in parts if _WORD.search(p)]


def words(text: str) -> list[str]:
    return _WORD.findall(text)


def count_syllables(word: str) -> int:
    """Vowel-group heuristic; good enough for relative comparisons."""
    w = word.lower().strip("'")
    if not w:
        return 0
    groups = re.findall(f"[{_VOWELS}]+", w)
    n = len(groups)
    if w.endswith("e") and not w.endswith(("le", "ee")) and n > 1:
        n -= 1
    return max(1, n)


def readability(text: str, language: str = "en") -> ReadabilityReport:
    sents = split_sentences(text)
    ws = words(_strip_markup(text))
    n_w, n_s = len(ws), max(1, len(sents))
    if n_w == 0:
        return ReadabilityReport(words=0, sentences=0, avg_sentence_words=0, max_sentence_words=0,
                                 flesch_reading_ease=0, fk_grade=0)
    syl = sum(count_syllables(w) for w in ws)
    asl = n_w / n_s
    asw = syl / n_w
    if language == "pt":
        # Flesch adapted to Brazilian Portuguese (Martins et al., 1996)
        fre = 248.835 - 1.015 * asl - 84.6 * asw
    else:
        fre = 206.835 - 1.015 * asl - 84.6 * asw
    fk = 0.39 * asl + 11.8 * asw - 15.59
    longest = max((len(words(s)) for s in sents), default=0)
    return ReadabilityReport(
        words=n_w,
        sentences=len(sents),
        avg_sentence_words=round(asl, 1),
        max_sentence_words=longest,
        flesch_reading_ease=round(max(0.0, min(121.0, fre)), 1),
        fk_grade=round(max(0.0, fk), 1),
    )


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def _stems(phrase: str) -> list[str]:
    toks = [t for t in re.findall(r"[a-z0-9]+", _norm(phrase)) if len(t) > 2]
    return [t[:5] for t in toks]


def concept_coverage(concepts: list[str], text: str) -> tuple[float, list[str]]:
    """Share of key concepts still present in the adapted text, plus the missing ones.

    A concept counts as present when every content word of it appears
    (prefix match on the first five letters, so plurals and inflections count).
    """
    if not concepts:
        return 1.0, []
    body = set(t[:5] for t in re.findall(r"[a-z0-9]+", _norm(text)) if len(t) > 2)
    missing = []
    for c in concepts:
        stems = _stems(c)
        if stems and not all(s in body for s in stems):
            missing.append(c)
    return round(1 - len(missing) / len(concepts), 3), missing


def long_sentences(text: str, limit: int) -> list[str]:
    return [s for s in split_sentences(text) if len(words(s)) > limit]


def novel_terms(original: str, adapted: str, min_len: int = 7) -> list[str]:
    """Long words in the adaptation whose stem never appears in the original.

    A cheap grounding signal: simplification should introduce *simpler* words, so new long
    words often mean new (possibly invented) content or harder vocabulary.
    """
    known = set(t[:6] for t in re.findall(r"[a-z0-9]+", _norm(original)))
    seen: list[str] = []
    for t in re.findall(r"[a-z]+", _norm(_strip_markup(adapted))):
        if len(t) >= min_len and t[:6] not in known and t not in seen:
            seen.append(t)
    return seen

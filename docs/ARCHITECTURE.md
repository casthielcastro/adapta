# Architecture

## Goals

1. Produce adapted lessons that keep the original learning objectives.
2. Make quality **measurable and visible**, not just "the model said so".
3. Never leave the teacher with an empty screen: degrade gracefully when the model or network fails.
4. Run anywhere: laptop, Docker, free hosting, any OpenAI-compatible model, or fully offline.

## Components

| Module | Responsibility |
|---|---|
| `models.py` | Pydantic v2 contracts: `LessonInput`, `LessonAnalysis`, `Adaptation`, `CriticReport`, `TraceEvent`, `PipelineResult`. Lenient pre-validators unwrap common small-model quirks (objects instead of strings, `"term: definition"` strings). |
| `llm.py` | `OpenAICompatibleClient` over HTTPX. JSON mode, automatic downgrade when a provider rejects `response_format`, retries on 408/409/425/429/5xx and transport errors with exponential backoff + jitter, honours `Retry-After`, tolerant JSON extraction (code fences, chatter). Config only from env vars or the session. |
| `agents.py` | Three agents sharing one pattern: **call -> validate -> one repair attempt with the validation errors -> rule-based fallback**. Every step emits a `TraceEvent`. |
| `tools.py` | Deterministic tools: sentence splitting that understands Markdown bullets, syllable heuristic, Flesch Reading Ease (English and the Brazilian Portuguese adaptation), Flesch-Kincaid grade, concept coverage with accent folding and prefix stemming, long-sentence detection, and a grounding check (`novel_terms`) that flags long words absent from the original lesson as possible added facts. |
| `heuristics.py` | Transparent offline implementations of Analyst and Adapter (objective detection, bigram concepts, definition patterns, clause splitting, profile-specific layouts). |
| `pipeline.py` | Orchestrator. Runs the Analyst once, then one worker per profile (`ThreadPoolExecutor`, `ADAPTA_MAX_WORKERS`). Each worker loops Adapter -> Critic up to `max_rounds`, feeding the Critic's issues back, and **keeps the best-scoring version** so a revision can never make the result worse. Failures are isolated per profile. |
| `storage.py` | SQLite history storing the full `PipelineResult` JSON. |
| `export.py` | Markdown and DOCX handouts (bold terms preserved, lists, page break per profile). |
| `app.py` / `cli.py` | Streamlit UI with live trace, scores, issues and downloads; CLI for batch use. |

## Critic scoring

```
score = 45 * concept_coverage
      + 25 * share of sentences within the profile's max length
      + 20 * readability fit (1 - max(0, FK_grade - target) / 6; ignored for the advanced profile)
      + 10 * share of objectives the LLM judge says are preserved (coverage is used when no LLM)
pass  = score >= 70 and coverage >= 0.8 and every judged objective preserved
```

The numbers come from code, so the LLM cannot "grade itself". The LLM judge only adds what code cannot check
(whether the meaning of each objective survived) plus concrete issues.

## Failure handling

| Failure | Behaviour |
|---|---|
| 429 / 5xx / timeout | Retry with backoff (respects `Retry-After`), up to 3 retries |
| Provider rejects JSON mode | Retry once without `response_format` |
| Reply is not JSON | Tolerant extraction; otherwise `LLMError` |
| JSON does not match schema | One repair prompt containing the validation errors |
| Still failing | Rule-based fallback for that step; trace marks it 🛟 |
| One profile crashes | Others still return; trace marks ❌ |
| History DB unavailable | Result is still shown |

## Scaling notes

- Profiles are independent, so work is parallel per profile; the analysis is computed once and shared.
- The pipeline is stateless apart from SQLite, so the UI can scale horizontally; for multi-user use, swap SQLite for
  Postgres and move the pipeline behind a queue worker.
- Cost per lesson with N profiles and R rounds is at most `1 + N * R * 2` LLM calls (plus repairs).

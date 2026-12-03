# 🧩 Adapta: one lesson in, one version for every learner out

Adapta is a multi-agent system that takes a single lesson and produces adapted versions for different learners
(reading support, attention support, language learners, advanced students). Every version is checked by a
**Critic** that combines an LLM judgement with **deterministic, measurable tests** (reading level, sentence length,
key-concept coverage). If a version fails, the Critic's feedback goes back to the Adapter for a revision.

> Built for the **Zyrelyx Global AI Hackathon** (Dec 1-7, 2026).

## Why

Teachers in a typical public-school classroom serve students with very different needs, and adapting materials by
hand for each of them takes hours every week. Generic chatbots can "simplify" a text, but they do not tell you
whether the result still teaches the same objectives or actually reads at the right level. Adapta does both, and
shows its evidence.

## What it does

1. **Analyst agent** extracts the learning objectives, key concepts and vocabulary that every version must keep.
2. **Adapter agent** (one run per learner profile, in parallel) rewrites the lesson using Universal Design for
   Learning (UDL) strategies for that profile: chunking, glossaries, sentence frames, extension challenges.
3. **Critic agent** measures each version with Python tools (Flesch-Kincaid grade, longest sentence,
   concept coverage, and a grounding check for terms that were not in the original) and asks the LLM whether each objective is preserved. Score below 70 or coverage below 80%
   means another round, with concrete feedback. The best version is kept.
4. Teachers review the scores, open issues and the agent trace, then download Markdown or printable **.docx**
   handouts. Past runs are saved in SQLite.

Works in **English and Brazilian Portuguese**.

## Quick start

```bash
git clone <this repo> && cd adapta
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Open http://localhost:8501, choose a sample lesson, and click **Adapt lesson**.

### Model options (no key required to try it)

| Mode | How | Key? |
|---|---|---|
| Offline rule-based | Default when nothing is configured | No |
| Local LLM via [Ollama](https://ollama.com) | `ollama pull llama3.1:8b` then `ADAPTA_LLM_PRESET=ollama` | No |
| Groq / OpenRouter / Gemini / OpenAI | `ADAPTA_LLM_PRESET=groq` + `ADAPTA_LLM_API_KEY=...` | Your own |
| Any OpenAI-compatible endpoint | `ADAPTA_LLM_BASE_URL` + `ADAPTA_LLM_MODEL` | Depends |

You can also choose the provider and paste a key in the sidebar; keys are kept only in the browser session and
never written to disk. See `.env.example`.

> The offline mode is a transparent rule-based fallback, not AI. It exists so the app always works, in CI and when a
> provider is down. The agents fall back to it automatically and the trace marks those steps with 🛟.

### CLI

```bash
python cli.py samples/photosynthesis_en.txt --title Photosynthesis --out adapted.md
python cli.py samples/ciclo_da_agua_pt.txt --title "Ciclo da água" --language pt --profiles reading_support
```

### Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

Tests cover the readability/coverage tools, the HTTP client (429 retry with `Retry-After`, JSON-mode fallback,
give-up path), schema-repair retries, the Critic -> Adapter revision loop, provider-down fallback, storage and export.
They use a scripted fake LLM and `httpx.MockTransport`, so they run offline.

### Docker

```bash
docker build -t adapta . && docker run -p 8501:8501 -e ADAPTA_LLM_PRESET=groq -e ADAPTA_LLM_API_KEY=... adapta
```

## Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

```
lesson ──▶ Analyst ──▶ objectives / concepts / vocabulary
                          │
          ┌───────────────┼────────────────┬───────────────┐   (thread pool, one per profile)
          ▼               ▼                ▼               ▼
       Adapter         Adapter          Adapter         Adapter
          │ ▲             │ ▲              │ ▲             │ ▲
          ▼ │ feedback    ▼ │              ▼ │             ▼ │
       Critic = LLM judge + readability + coverage tools  (max N rounds, keep best)
          │
          ▼
   Streamlit UI · trace · SQLite history · Markdown / DOCX export
```

## Project layout

```
adapta/
  models.py      Pydantic contracts for every agent input/output
  profiles.py    UDL-based learner profiles
  llm.py         OpenAI-compatible client: retries, backoff, JSON extraction
  agents.py      Analyst, Adapter, Critic (validate -> repair -> fallback)
  tools.py       Deterministic readability and concept-coverage tools
  heuristics.py  Rule-based offline fallback
  pipeline.py    Orchestrator with parallel profiles and revision loop
  storage.py     SQLite run history
  export.py      Markdown and DOCX export
app.py           Streamlit UI
cli.py           Command line
tests/           pytest suite (offline)
```

## Limitations

- Readability formulas are approximations (syllables are estimated) and are used as signals, not verdicts.
- Learner profiles describe instructional needs, not diagnoses. A teacher always reviews the output.
- Small local models sometimes return malformed JSON; the repair step and fallback handle it, but larger models give
  better adaptations.

## Credits

See [THIRD_PARTY.md](THIRD_PARTY.md). License: MIT.

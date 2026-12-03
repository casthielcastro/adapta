# Devpost submission text

**Project name:** Adapta

**Tagline (max ~200 chars):** One lesson in, one version for every learner out: a multi-agent system that adapts
lessons with Universal Design for Learning and proves each version still teaches the same objectives.

**Built with (tags):** python, streamlit, pydantic, httpx, sqlite, ollama, openai-compatible-api, llm, multi-agent, python-docx

**Links:** GitHub repo URL · live demo URL · YouTube (unlisted) video URL

---

## Inspiration

I worked in public education in Brazil for 19 years, as a teacher and later as a school principal. In almost every
classroom, the same lesson has to reach students who decode slowly, students who lose focus in long texts,
students still learning the language, and students who are ready for more. Teachers know how to adapt material,
but doing it by hand for every group, every week, is one of the first things that gets dropped when time runs out.

AI chatbots can "simplify" a text, but a teacher cannot trust a black box: did the simpler version keep the
objective? Is it really easier to read? I wanted a tool that adapts the lesson **and shows the evidence**.

## What it does

Adapta takes one lesson and produces one version per learner profile (reading support, attention support,
language learner, advanced/enrichment):

- An **Analyst** agent extracts the learning objectives, key concepts and vocabulary that every version must keep.
- An **Adapter** agent per profile rewrites the lesson in parallel using Universal Design for Learning strategies:
  short sentences and glossaries, chunked steps with checkpoints, sentence frames, or extension challenges.
- A **Critic** agent scores each version with deterministic tools (Flesch-Kincaid grade, longest sentence,
  key-concept coverage) plus an LLM check of each objective. Failing versions go back to the Adapter with concrete
  feedback, and the best version is kept.
- The teacher sees scores, open issues and a full agent trace, then downloads Markdown or printable .docx handouts.
  Runs are saved to history. It works in English and Brazilian Portuguese.

## How we built it

- **Python + Streamlit** for the app, plus a CLI.
- **Pydantic v2** contracts for every agent output; lenient pre-validators handle common small-model quirks.
- A provider-agnostic **OpenAI-compatible client** on HTTPX: JSON mode with automatic downgrade, retries with
  exponential backoff and `Retry-After`, tolerant JSON extraction. It runs with a local model through Ollama
  (no key), or with Groq, OpenRouter, Gemini or OpenAI through environment variables.
- Each agent follows **call -> validate -> repair -> fallback**: if the model returns invalid JSON it gets one repair
  prompt with the validation errors; if the provider still fails, a transparent rule-based implementation takes
  over so the teacher never gets an empty screen.
- An orchestrator runs profiles in a **thread pool** and loops Adapter and Critic up to N rounds.
- Readability uses Flesch Reading Ease and Flesch-Kincaid, with the Brazilian Portuguese Flesch adaptation
  (Martins et al., 1996).
- **SQLite** history, **python-docx** export, and a **pytest** suite that runs offline with a scripted fake LLM and
  `httpx.MockTransport`.

## Challenges we ran into

- **Small models break JSON.** While testing with a 3B local model, the Analyst returned objectives as objects
  instead of strings and failed validation. That led to the repair step and the lenient validators.
- **Letting the model grade itself is not enough.** We moved reading level, sentence length and concept coverage
  into code so the score is reproducible, and kept the LLM judge only for what code cannot check.
- **Timeouts on CPU.** Running several profiles in parallel on a local CPU model caused timeouts. We made timeout and
  concurrency configurable and made the pipeline fall back per step instead of failing the whole run.
- **Revisions can make things worse.** The orchestrator keeps the best-scoring version across rounds.

## Accomplishments that we're proud of

- A working end-to-end multi-agent loop where quality is **measured**, not assumed.
- It degrades gracefully: offline, rate-limited or provider-down, it still returns usable material and says so.
- It is bilingual (English and Brazilian Portuguese) from day one.
- It runs with no paid API at all.

## What we learned

- Structured outputs plus validation and repair matter more than prompt wording for reliability.
- Deterministic tools make an agent's feedback specific ("3 sentences over 14 words") and therefore actionable.
- In education, the teacher must stay in the loop; showing evidence builds more trust than polished text.

## What's next for Adapta

- Upload PDF/DOCX lessons and keep images with generated alt text.
- Teacher-defined profiles and class rosters (no student data needed).
- Alignment with curricula such as Brazil's BNCC and Common Core.
- Text-to-speech for read-aloud versions.
- A small evaluation set reviewed by teachers to calibrate the Critic thresholds.

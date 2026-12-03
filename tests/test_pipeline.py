from pathlib import Path

from adapta.export import result_docx, result_markdown
from adapta.llm import LLMError
from adapta.models import LessonInput
from adapta.pipeline import Pipeline
from adapta.storage import list_runs, load_run, save_run

SAMPLE = (Path(__file__).resolve().parents[1] / "samples" / "photosynthesis_en.txt").read_text()


def lesson(lang="en"):
    return LessonInput(title="Photosynthesis", language=lang, text=SAMPLE)


class FakeLLM:
    """Scripted LLM: the first adaptation drops a concept, the revision fixes it."""

    name = "fake"

    def __init__(self):
        self.adapt_calls = 0

    def complete_json(self, system, user, temperature=0.2):
        if "instructional designer" in system:
            return {"learning_objectives": ["Explain how plants make food"],
                    "key_concepts": ["photosynthesis", "chlorophyll", "glucose"],
                    "vocabulary": [{"term": "glucose", "definition": "a simple sugar"}],
                    "summary": "Plants make sugar from light."}
        if "adapt lessons" in system:
            self.adapt_calls += 1
            text = "Plants use **photosynthesis**. **Chlorophyll** takes in light."
            if "reviewer found" in user:
                text += " Plants make **glucose**, a sugar."
            return {"adapted_text": text, "scaffolds": ["frame"], "glossary": [],
                    "check_for_understanding": ["What is photosynthesis?", "What is glucose?"]}
        if "strict reviewer" in system:
            return {"objectives_preserved": [True], "issues": []}
        raise AssertionError(system)


class BrokenLLM:
    name = "broken"

    def complete_json(self, *a, **k):
        raise LLMError("provider down")


class InvalidThenValidLLM(FakeLLM):
    def __init__(self):
        super().__init__()
        self.analyst_calls = 0

    def complete_json(self, system, user, temperature=0.2):
        if "instructional designer" in system:
            self.analyst_calls += 1
            if self.analyst_calls == 1:
                return {"learning_objectives": []}  # invalid: min_length=1, missing fields
        return super().complete_json(system, user, temperature)


def test_offline_pipeline_runs_all_profiles():
    r = Pipeline(None).run(lesson())
    assert len(r.results) == 4
    assert all(p.critic.concept_coverage >= 0.8 for p in r.results)
    assert r.provider.startswith("offline")
    assert "Today's goal" in r.results[0].adaptation.adapted_text


def test_portuguese_offline():
    text = (Path(__file__).resolve().parents[1] / "samples" / "ciclo_da_agua_pt.txt").read_text()
    r = Pipeline(None).run(LessonInput(title="Ciclo da água", language="pt", text=text), ["reading_support"])
    assert "Objetivo de hoje" in r.results[0].adaptation.adapted_text


def test_critic_feedback_triggers_revision():
    llm = FakeLLM()
    r = Pipeline(llm, max_rounds=2).run(lesson(), ["reading_support"])
    res = r.results[0]
    assert res.rounds == 2
    assert res.critic.concept_coverage == 1.0
    assert any(e.step == "revise" for e in r.trace)


def test_schema_repair_retry():
    llm = InvalidThenValidLLM()
    r = Pipeline(llm, max_rounds=1).run(lesson(), ["advanced"])
    assert llm.analyst_calls == 2
    assert any(e.status == "retry" for e in r.trace)
    assert r.analysis.key_concepts == ["photosynthesis", "chlorophyll", "glucose"]


def test_graceful_fallback_when_provider_down():
    r = Pipeline(BrokenLLM(), max_rounds=1).run(lesson(), ["attention_support"])
    assert len(r.results) == 1
    assert any(e.status == "fallback" for e in r.trace)


def test_storage_and_exports(tmp_path):
    r = Pipeline(None).run(lesson(), ["reading_support", "advanced"])
    db = str(tmp_path / "runs.sqlite3")
    run_id = save_run(r, db)
    assert list_runs(path=db)[0][0] == run_id
    assert load_run(run_id, db).lesson.title == "Photosynthesis"
    assert "# Photosynthesis: Reading support" in result_markdown(r)
    assert result_docx(r)[:2] == b"PK"

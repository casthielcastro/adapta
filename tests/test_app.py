"""UI smoke test with Streamlit's AppTest (runs offline)."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def test_app_runs_sample_end_to_end(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("ADAPTA_DB_PATH", str(tmp_path / "ui.sqlite3"))
    for k in ("ADAPTA_LLM_PRESET", "ADAPTA_LLM_BASE_URL", "ADAPTA_LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    assert not at.exception
    sample = next(s for s in at.selectbox if s.label.startswith("Start from a sample"))
    sample.select("Photosynthesis (EN, Grade 7 Science)").run()
    assert "Photosynthesis" in at.text_area[0].value
    at.button[0].click().run()
    assert not at.exception
    assert any("Critic score" in m.label for m in at.metric)

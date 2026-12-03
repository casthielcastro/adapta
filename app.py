"""Adapta - Streamlit UI.  Run:  streamlit run app.py"""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from adapta.export import profile_markdown, result_docx, result_markdown
from adapta.llm import PRESETS, OpenAICompatibleClient, client_from_env
from adapta.models import LessonInput, PipelineResult, TraceEvent
from adapta.pipeline import Pipeline
from adapta.profiles import PROFILES
from adapta.storage import list_runs, load_run, save_run

SAMPLES = {
    "Photosynthesis (EN, Grade 7 Science)": ("Photosynthesis", "en", "Grade 7", "Science", "samples/photosynthesis_en.txt"),
    "Ciclo da água (PT-BR, 6º ano Ciências)": ("Ciclo da água", "pt", "6º ano", "Ciências", "samples/ciclo_da_agua_pt.txt"),
}
STATUS_ICON = {"ok": "✅", "retry": "🔁", "fallback": "🛟", "error": "❌"}

st.set_page_config(page_title="Adapta - one lesson, every learner", page_icon="🧩", layout="wide")


def sidebar_llm() -> OpenAICompatibleClient | None:
    st.sidebar.header("Model provider")
    env_client = client_from_env()
    options = ["Offline (rule-based, no key)"] + list(PRESETS) + ["custom"]
    default = 0
    if env_client:
        options.insert(1, "From environment")
        default = 1
    choice = st.sidebar.selectbox("Provider", options, index=default,
                                  help="Any OpenAI-compatible endpoint. Keys stay in this session only.")
    if choice.startswith("Offline"):
        st.sidebar.caption("Runs fully offline with transparent rules. Connect a model for real AI adaptations.")
        return None
    if choice == "From environment":
        st.sidebar.caption(f"Using {env_client.name}")
        return env_client
    preset = PRESETS.get(choice, {"base_url": "", "model": ""})
    base = st.sidebar.text_input("Base URL", preset["base_url"])
    model = st.sidebar.text_input("Model", preset["model"])
    key = st.sidebar.text_input("API key", type="password", value="",
                                help="Not needed for local Ollama. Never stored on disk.")
    if not base or not model:
        st.sidebar.warning("Base URL and model are required.")
        return None
    return OpenAICompatibleClient(base_url=base, model=model, api_key=key or None)


def render_result(result: PipelineResult) -> None:
    a = result.analysis
    c1, c2, c3 = st.columns(3)
    c1.metric("Profiles adapted", len(result.results))
    avg = sum(r.critic.score for r in result.results) / max(1, len(result.results))
    c2.metric("Average critic score", f"{avg:.0f}/100")
    c3.metric("Total time", f"{result.total_ms/1000:.1f}s")
    st.caption(f"Provider: {result.provider}")

    with st.expander("🔎 Analyst: what every version must preserve", expanded=False):
        st.markdown("**Learning objectives**\n" + "\n".join(f"- {o}" for o in a.learning_objectives))
        st.markdown("**Key concepts:** " + ", ".join(f"`{k}`" for k in a.key_concepts))
        if a.vocabulary:
            st.markdown("**Vocabulary**\n" + "\n".join(f"- **{v.term}**: {v.definition}" for v in a.vocabulary))

    tabs = st.tabs([r.profile.name for r in result.results] + ["🧭 Agent trace"])
    for tab, r in zip(tabs, result.results):
        with tab:
            left, right = st.columns([2, 1])
            with left:
                st.markdown(profile_markdown(result.lesson.title, r))
                st.download_button("Download Markdown", profile_markdown(result.lesson.title, r),
                                   file_name=f"{r.profile.id}.md", key=f"md-{r.profile.id}")
            with right:
                cr = r.critic
                st.metric("Critic score", f"{cr.score:.0f}/100", "pass" if cr.passed else "needs teacher review",
                          delta_color="normal" if cr.passed else "inverse")
                st.progress(cr.concept_coverage, text=f"Concept coverage {cr.concept_coverage:.0%}")
                if cr.readability:
                    st.write(f"Reading grade (FK): **{cr.readability.fk_grade}** · target ≈ {r.profile.target_grade}")
                    st.write(f"Longest sentence: **{cr.readability.max_sentence_words}** words · "
                             f"limit {r.profile.max_sentence_words}")
                st.write(f"Adapt/critique rounds: **{r.rounds}**")
                if cr.objectives_preserved:
                    st.write("Objectives preserved: " + " ".join("✅" if x else "⚠️" for x in cr.objectives_preserved))
                if cr.issues:
                    st.warning("Open issues:\n" + "\n".join(f"- {i}" for i in cr.issues))
                st.caption("UDL: " + "; ".join(r.profile.udl_principles))
    with tabs[-1]:
        st.dataframe([{"": STATUS_ICON[e.status], "agent": e.agent, "profile": e.profile_id or "-",
                       "step": e.step, "ms": e.ms, "detail": e.detail} for e in result.trace],
                     use_container_width=True, hide_index=True)

    d1, d2 = st.columns(2)
    d1.download_button("⬇️ All profiles (.md)", result_markdown(result), file_name="adapta_lesson.md")
    try:
        d2.download_button("⬇️ Printable handouts (.docx)", result_docx(result), file_name="adapta_lesson.docx")
    except ImportError:
        d2.caption("Install python-docx for .docx export.")


def main() -> None:
    st.title("🧩 Adapta")
    st.markdown("**One lesson in, one version for every learner out.** A multi-agent pipeline "
                "(Analyst → Adapter ⇄ Critic) that adapts a lesson for different learners using Universal Design "
                "for Learning, and checks each version with measurable readability and concept-coverage tests.")
    llm = sidebar_llm()
    rounds = st.sidebar.slider("Max adapt/critique rounds", 1, 3, 2)

    new_tab, hist_tab = st.tabs(["New adaptation", "History"])
    with new_tab:
        sample = st.selectbox("Start from a sample (optional)", ["-"] + list(SAMPLES))
        title, lang, grade, subject, text = "", "en", "Grade 7", "Science", ""
        if sample != "-":
            title, lang, grade, subject, path = SAMPLES[sample]
            text = Path(path).read_text(encoding="utf-8")
        with st.form("lesson"):
            c1, c2, c3, c4 = st.columns([3, 1, 1, 1])
            title = c1.text_input("Lesson title", title)
            subject = c2.text_input("Subject", subject)
            grade = c3.text_input("Grade", grade)
            lang = c4.selectbox("Language", ["en", "pt"], index=0 if lang == "en" else 1)
            text = st.text_area("Lesson text (start with the objective, e.g. 'Students will...')", text, height=220)
            chosen = st.multiselect("Learner profiles", list(PROFILES), default=list(PROFILES),
                                    format_func=lambda i: PROFILES[i].name)
            go = st.form_submit_button("Adapt lesson", type="primary")
        if go:
            try:
                lesson = LessonInput(title=title or "Untitled lesson", subject=subject, grade_level=grade,
                                     language=lang, text=text)
            except Exception as exc:
                st.error(f"Please check the lesson: {exc}")
                return
            if not chosen:
                st.error("Pick at least one learner profile.")
                return
            with st.status("Agents at work…", expanded=True) as status:
                lines = []

                def on_event(ev: TraceEvent) -> None:
                    lines.append(f"{STATUS_ICON[ev.status]} **{ev.agent}**"
                                 f"{' · ' + ev.profile_id if ev.profile_id else ''}: {ev.step} {ev.detail}")

                result = Pipeline(llm, max_rounds=rounds, on_event=on_event).run(lesson, chosen)
                for line in lines:
                    st.markdown(line)
                status.update(label=f"Done in {result.total_ms/1000:.1f}s", state="complete", expanded=False)
            try:
                save_run(result)
            except Exception as exc:  # history is optional; never block the result
                st.caption(f"History not saved: {exc}")
            st.session_state["result"] = result
        if "result" in st.session_state:
            render_result(st.session_state["result"])
    with hist_tab:
        try:
            runs = list_runs()
        except Exception:
            runs = []
        if not runs:
            st.info("No runs yet.")
        for run_id, created, t, provider, score in runs:
            if st.button(f"#{run_id} · {t} · score {score} · {provider} · {created} UTC", key=f"run-{run_id}"):
                loaded = load_run(run_id)
                if loaded:
                    st.session_state["result"] = loaded
                    st.rerun()


main()

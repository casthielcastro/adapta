from adapta.tools import concept_coverage, long_sentences, readability, split_sentences


def test_readability_simple_text_is_easier():
    easy = readability("The cat sat. The dog ran. We play.")
    hard = readability("Photosynthetic organisms convert electromagnetic radiation into biochemical energy "
                       "through complicated intracellular mechanisms.")
    assert easy.fk_grade < hard.fk_grade
    assert easy.flesch_reading_ease > hard.flesch_reading_ease


def test_markdown_bullets_count_as_sentences():
    assert len(split_sentences("- First idea\n- Second idea\n**Bold** third.")) == 3


def test_concept_coverage_handles_inflection_and_accents():
    cov, missing = concept_coverage(["chloroplast", "evaporação", "carbon dioxide"],
                                    "Chloroplasts are green. A evaporacao acontece.")
    assert missing == ["carbon dioxide"]
    assert round(cov, 2) == 0.67


def test_long_sentences():
    text = "Short one. " + " ".join(["word"] * 20) + "."
    assert len(long_sentences(text, 10)) == 1


def test_models_coerce_small_model_quirks():
    from adapta.models import LessonAnalysis

    a = LessonAnalysis.model_validate({
        "learning_objectives": [{"objective": "Explain photosynthesis"}],
        "key_concepts": "photosynthesis",
        "vocabulary": ["glucose: a simple sugar", {"word": "stomata", "meaning": "leaf openings"}],
    })
    assert a.learning_objectives == ["Explain photosynthesis"]
    assert a.key_concepts == ["photosynthesis"]
    assert [v.term for v in a.vocabulary] == ["glucose", "stomata"]


def test_novel_terms_flags_new_long_words():
    from adapta.tools import novel_terms

    orig = "Plants use sunlight to make glucose."
    assert novel_terms(orig, "Plants use **sunlight**. They make glucose.") == []
    assert novel_terms(orig, "Mitochondria perform respiration.") == ["mitochondria", "perform", "respiration"]

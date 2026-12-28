"""
End-to-end tests for the quiz flow, using Streamlit's built-in AppTest
(runs app.py headless, no browser needed).

Run from the XLearnAI folder:
    python -m pytest tests -v

What is covered (from the PR #2 review):
  * submitting an answer opens the review screen and logs the answer once
  * the logged response time is measured at submit, not after AI processing
  * all specialties and levels use a 30-second limit, with exact timeout logging
  * a round keeps to the chosen level, body part and specialty, with no repeats
  * harder levels really do contain smaller, fainter fractures
  * the dental quiz asks dental questions and never uses the bone AI
  * if the AI fails, the answer is kept, the quiz is not stuck, retry works,
    and the student can carry on without the AI
"""
import json
import os
import sys
import time

import pytest
from streamlit.testing.v1 import AppTest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import case_library  # noqa: E402
import feedback  # noqa: E402  (the app's own logger; we point it at a temp folder)


# ------------------------------------------------------------------ helpers
@pytest.fixture
def app(tmp_path, monkeypatch):
    """A fresh app at the 'Question 1' screen, logging to a temporary folder."""
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(feedback, "LOG_DIR", str(tmp_path))
    monkeypatch.setattr(feedback, "EVENTS_CSV", str(tmp_path / "events.csv"))
    monkeypatch.setattr(feedback, "FEEDBACK_CSV", str(tmp_path / "feedback.csv"))
    monkeypatch.setattr(feedback.sheet_storage, "settings", lambda: {"backend": "local"})
    monkeypatch.delenv("XLEARN_TEST_AI_DELAY", raising=False)
    monkeypatch.delenv("XLEARN_TEST_AI_FAIL", raising=False)

    import streamlit as st
    st.cache_data.clear()                     # AI results are cached per image

    at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=180)
    at.run()
    click(at, "Quiz Mode")
    click(at, "Start quiz")
    assert "Question 1 of 5" in page_text(at)
    at.tmp_path = tmp_path
    return at


def click(at, label):
    buttons = [b for b in at.button if b.label == label]
    assert buttons, f"no button labelled {label!r}; buttons: {[b.label for b in at.button]}"
    buttons[0].click().run()
    assert not at.exception, at.exception


def page_text(at):
    parts = [m.value for m in at.markdown] + [c.value for c in at.caption]
    parts += [w.value for w in at.warning] + [i.value for i in at.info]
    return "\n".join(str(p) for p in parts)


def answer(at, choice, confidence=None, question=case_library.QUESTIONS["bones"]):
    radio = [r for r in at.radio if r.label == question][0]
    radio.set_value(choice).run()
    if confidence is not None:
        at.select_slider[0].set_value(confidence).run()


def answers_logged(at):
    path = at.tmp_path / "events.csv"
    if not path.exists():
        return []
    import csv
    with open(path, newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["event"] == "quiz_answer"]
    return [json.loads(r["detail"]) for r in rows]


# ------------------------------------------------------------------ tests
def test_submit_opens_review_and_logs_once(app):
    answer(app, "Fractured", confidence=4)
    click(app, "Check answer")

    assert app.session_state.quiz_phase == "review"
    text = page_text(app)
    assert "Correct answer:" in text
    assert "**The AI" in text

    logged = answers_logged(app)
    assert len(logged) == 1
    assert logged[0]["answer"] == "Fractured" and logged[0]["confidence"] == 4
    assert "ai_correct" in logged[0] and "ai_error" not in logged[0]

    # extra reruns on the review screen must not log or score the answer again
    app.run()
    app.run()
    assert len(answers_logged(app)) == 1
    assert len(app.session_state.history) == 1


def test_response_time_excludes_ai_processing(app, monkeypatch):
    monkeypatch.setenv("XLEARN_TEST_AI_DELAY", "4")
    answer(app, "Normal", confidence=2)
    time.sleep(1.0)                                   # the student "thinks" ~1 s

    started = time.time()
    click(app, "Check answer")
    took = time.time() - started

    logged = answers_logged(app)[0]
    assert took >= 4, "the simulated AI delay should have happened"
    assert logged["seconds"] < 3.5, f"logged {logged['seconds']} s, AI time leaked into it"


@pytest.mark.parametrize("specialty", list(case_library.SPECIALTIES))
@pytest.mark.parametrize("level", case_library.LEVELS)
def test_timeout_is_30_seconds_in_every_mode(app, monkeypatch, specialty, level):
    monkeypatch.setenv("XLEARN_TEST_AI_FAIL", "99")
    click(app, "Return")
    click(app, "Quiz Mode")
    app.selectbox[0].set_value(specialty).run()
    app.radio[0].set_value(level).run()
    click(app, "Start quiz")
    assert app.session_state.specialty == specialty and app.session_state.level == level
    app.session_state.question_start_time = time.time() - 31
    app.run()
    assert not app.exception
    assert app.session_state.quiz_phase == "review" and "Time's up" in page_text(app)
    logged = answers_logged(app)[0]
    assert logged["correct"] is False and logged["seconds"] == 30
    assert logged["answered"] is False and logged["timed_out"] is True
    assert logged["time_limit"] == 30 and logged["confidence"] is None
    assert app.session_state.history[-1]["answer"] == "Time ran out"
    app.run()
    assert len(answers_logged(app)) == 1
    click(app, "Next question")
    assert app.session_state.quiz_phase == "question"
    assert time.time() - app.session_state.question_start_time < 10


def test_selecting_answer_does_not_reset_deadline_and_late_submit_is_not_scored(app, monkeypatch):
    monkeypatch.setenv("XLEARN_TEST_AI_FAIL", "99")
    start = app.session_state.question_start_time
    answer(app, app.session_state.case["answer"], confidence=5)
    assert app.session_state.question_start_time == start
    app.session_state.question_start_time = time.time() - 31
    click(app, "Check answer")
    assert "Time's up" in page_text(app)
    assert app.session_state.score == 0
    logged = answers_logged(app)
    assert len(logged) == 1 and logged[0]["answer"] is None


def test_ai_failure_keeps_answer_and_retry_works(app, monkeypatch):
    monkeypatch.setenv("XLEARN_TEST_AI_FAIL", "1")    # first AI call fails
    answer(app, "Fractured", confidence=5)
    score_before = app.session_state.score
    click(app, "Check answer")

    # answer kept and logged, quiz not stuck
    assert app.session_state.quiz_phase == "review"
    assert app.session_state.answer_submitted is True
    assert "couldn't analyse" in page_text(app)
    logged = answers_logged(app)
    assert len(logged) == 1 and "ai_error" in logged[0]
    assert logged[0]["confidence"] == 5
    assert app.session_state.score == score_before + (1 if logged[0]["correct"] else 0)

    # retry succeeds and shows the AI's opinion; nothing is logged twice
    click(app, "Try the AI again")
    assert "**The AI" in page_text(app)
    assert len(answers_logged(app)) == 1


def test_ai_failure_student_can_continue(app, monkeypatch):
    monkeypatch.setenv("XLEARN_TEST_AI_FAIL", "99")   # AI keeps failing
    answer(app, "Not sure")
    click(app, "Check answer")
    assert "couldn't analyse" in page_text(app)

    click(app, "Next question")
    assert "Question 2 of 5" in page_text(app)
    assert app.session_state.quiz_phase == "question"
    assert app.session_state.answer_submitted is False


# ------------------------------------------------------- the graded case library
CASES = case_library.load_cases()


def test_every_case_is_usable():
    assert len({c["file"] for c in CASES}) == len(CASES)
    for c in CASES:
        assert os.path.exists(c["path"]), c["file"]
        assert c["level"] in case_library.LEVELS and c["why"]
        assert c["answer"] in case_library.ANSWERS[c["track"]]
        assert bool(c["marks"]) == (c["answer"] != "Normal"), c["file"]


def test_levels_follow_the_image():
    """Typical fracture outline must shrink from easy to medium to hard, in every body part."""
    import cv2
    import numpy as np
    for region in case_library.SPECIALTIES["Orthopaedics"]["regions"]:
        sizes = [np.median([
            sum(cv2.contourArea(np.array(m, dtype="float32")) for m in c["marks"])
            for c in CASES if c["region"] == region and c["level"] == level and c["marks"]
        ]) for level in case_library.LEVELS]
        assert sizes[0] > sizes[1] > sizes[2], (region, sizes)


def test_every_round_is_full_balanced_and_on_level():
    for name, info in case_library.SPECIALTIES.items():
        for region in info["regions"] or [None]:
            for level in case_library.LEVELS:
                got = case_library.pick_round(CASES, info["track"], region, level, 5)
                assert len({c["file"] for c in got}) == 5
                assert {c["level"] for c in got} == {level}
                assert region is None or {c["region"] for c in got} == {region}
                assert len({c["answer"] for c in got}) >= 2


def test_second_round_shows_new_cases():
    first = case_library.pick_round(CASES, "dental", None, "hard", 5)
    seen = {c["file"] for c in first}
    second = case_library.pick_round(CASES, "dental", None, "hard", 5, seen=seen)
    assert not seen & {c["file"] for c in second}


def test_dental_quiz_never_uses_the_bone_ai(app, monkeypatch):
    monkeypatch.setenv("XLEARN_TEST_AI_FAIL", "99")   # would show a warning if the AI ran
    click(app, "Return")
    click(app, "Quiz Mode")
    app.selectbox[0].set_value("Dentistry").run()
    app.radio[0].set_value("hard").run()
    click(app, "Start quiz")
    case = app.session_state.case
    assert case["track"] == "dental" and case["level"] == "hard"
    answer(app, case["answer"], confidence=4, question=case_library.QUESTIONS["dental"])
    click(app, "Check answer")
    text = page_text(app)
    assert "Correct" in text and "couldn't analyse" not in text and "The AI" not in text
    assert answers_logged(app)[-1]["specialty"] == "Dentistry"


def test_full_round_reaches_results(app):
    for n in range(5):
        answer(app, app.session_state.case["answer"], confidence=5)
        click(app, "Check answer")
        click(app, "See my results" if n == 4 else "Next question")
    assert app.session_state.quiz_finished and app.session_state.score == 5
    assert "Excellent" in page_text(app)


def scrolls_to_top(app):
    return any("scrollTop" in getattr(e.proto, "srcdoc", "") for e in app.get("iframe"))


def test_each_new_screen_starts_at_the_top(app, monkeypatch):
    """The verdict and the score used to open above the visible part of the page."""
    monkeypatch.setenv("XLEARN_TEST_AI_FAIL", "99")
    assert scrolls_to_top(app)                                    # question 1 just opened
    app.radio[0].set_value(app.session_state.case["answer"]).run()
    assert not scrolls_to_top(app)                                # same screen: leave it alone
    click(app, "Check answer")
    assert scrolls_to_top(app)                                    # verdict
    click(app, "Next question")
    assert scrolls_to_top(app)                                    # question 2

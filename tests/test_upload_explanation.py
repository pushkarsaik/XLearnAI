"""Display-coordinate geometry and the upload-only teaching section."""
import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fracture_explanation import candidate_regions, classifier_evidence, primary_region


def test_regions_use_original_non_square_coordinates_and_clip_crops():
    mask = np.zeros((90, 180), dtype=bool)
    mask[2:8, 150:178] = True
    mask[74:89, 1:22] = True
    regions = candidate_regions(mask)
    assert [r["position"] for r in regions] == ["lower left", "upper right"]
    assert regions[0]["bbox"] == (1, 74, 22, 89)
    for r in regions:
        x0, y0, x1, y1 = r["crop"]
        assert 0 <= x0 < x1 <= 180 and 0 <= y0 < y1 <= 90
    assert candidate_regions(np.zeros_like(mask)) == []


def test_evidence_preserves_inconclusive_and_negative_results():
    assert "reached" in classifier_evidence(.5, .8)
    assert "below" in classifier_evidence(.1, .49)
    assert "inconclusive" in classifier_evidence(.2, .5)


def test_primary_region_prefers_stronger_response_and_preserves_image_geometry():
    mask = np.zeros((90, 180), dtype=bool)
    mask[1:30, 1:30] = True
    mask[75:85, 150:160] = True
    scores = np.zeros(mask.shape)
    scores[1:30, 1:30] = .5
    scores[75:85, 150:160] = 2.
    selected, regions = primary_region(mask, scores)
    assert selected.shape == mask.shape
    assert len(regions) == 1 and regions[0]["position"] == "lower right"
    assert selected[80, 155] and not selected[15, 15]
    empty, regions = primary_region(np.zeros_like(mask), scores)
    assert not empty.any() and regions == []


def test_upload_explanation_is_cached_and_not_in_quiz(tmp_path, monkeypatch):
    import streamlit as st
    from streamlit.testing.v1 import AppTest
    import feedback
    import gradcam
    import localization

    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(feedback, "LOG_DIR", str(tmp_path))
    monkeypatch.setattr(feedback, "EVENTS_CSV", str(tmp_path / "events.csv"))
    monkeypatch.setattr(feedback.sheet_storage, "settings", lambda: {"backend": "local"})
    image = io.BytesIO()
    Image.new("RGB", (180, 90), "gray").save(image, format="PNG")
    image.seek(0)
    monkeypatch.setattr(st, "file_uploader", lambda *a, **kw: image)
    monkeypatch.setattr(gradcam, "assess_views", lambda *args: (.7, np.zeros((16, 16)), "Inconclusive — predictions differ across views", (.2, .8)))
    calls = []

    def fake_mask(model, im, return_scores=False):
        calls.append(im.size)
        mask = np.zeros((im.height, im.width), dtype=bool)
        mask[15:25, 120:140] = True
        mask[60:80, 5:35] = True
        scores = np.zeros(mask.shape)
        scores[15:25, 120:140] = 2.
        scores[60:80, 5:35] = .5
        return (mask, scores) if return_scores else mask

    monkeypatch.setattr(localization, "predict_mask", fake_mask)
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180).run()
    at.session_state.page = "doubt_solver"
    at.run()
    assert not at.exception
    assert calls == [(180, 90)]
    assert at.session_state.ds_localization["regions"][0]["position"] == "upper right"
    assert len(at.session_state.ds_localization["regions"]) == 1
    overlay = at.session_state.ds_localization["overlay"]
    assert overlay.size == (180, 90)
    assert overlay.getpixel((20, 70)) == (128, 128, 128)
    text = "\n".join(m.value for m in at.markdown)
    assert "general teaching points" in text and "inconclusive" in text
    assert any("Where and why" in s.value for s in at.subheader)
    at.radio[0].set_value("Highlighted area (experimental)").run()
    assert not at.exception and len(calls) == 1
    at.session_state.page = "quiz_mode"
    at.run()
    assert not at.exception
    assert not any("Where and why" in s.value for s in at.subheader)


def test_localization_model_failure_keeps_explanation_available(tmp_path, monkeypatch):
    import streamlit as st
    from streamlit.testing.v1 import AppTest
    import feedback
    import gradcam
    import localization

    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(feedback, "LOG_DIR", str(tmp_path))
    monkeypatch.setattr(feedback, "EVENTS_CSV", str(tmp_path / "events.csv"))
    monkeypatch.setattr(feedback.sheet_storage, "settings", lambda: {"backend": "local"})
    image = io.BytesIO()
    Image.new("RGB", (90, 180), "gray").save(image, format="PNG")
    monkeypatch.setattr(st, "file_uploader", lambda *a, **kw: image)
    monkeypatch.setattr(gradcam, "assess_views", lambda *args: (.7, np.zeros((16, 16)), "No fracture detected by the classifier", (.1, .4)))

    def fail(*args):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(localization, "predict_mask", fail)
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180).run()
    at.session_state.page = "doubt_solver"
    at.run()
    assert not at.exception
    assert any("could not analyse" in i.value for i in at.info)
    assert any(b.label == "Retry region analysis" for b in at.button)
    assert any("Where and why" in s.value for s in at.subheader)

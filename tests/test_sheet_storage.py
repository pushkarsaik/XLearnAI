"""Storage contract tests; no live Google credentials or network required."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import feedback
import sheet_storage


class Tab:
    def __init__(self, header=()):
        self.rows = [list(header)] if header else []
        self.options = []

    def row_values(self, number):
        return self.rows[number - 1] if len(self.rows) >= number else []

    def update(self, *, range_name, values, value_input_option):
        assert range_name == "A1" and value_input_option == "RAW"
        self.rows = values

    def col_values(self, col):
        return [row[col - 1] for row in self.rows if len(row) >= col]

    def append_row(self, values, **options):
        self.options.append(options)
        self.rows.append(values)

    def get_all_values(self):
        return self.rows


class Book:
    def __init__(self, tab=None):
        self.tabs = {} if tab is None else {"feedback": tab}

    def worksheet(self, title):
        import gspread
        if title not in self.tabs:
            raise gspread.WorksheetNotFound(title)
        return self.tabs[title]

    def add_worksheet(self, title, **kwargs):
        self.tabs[title] = Tab()
        return self.tabs[title]


def test_initializes_tabs_uses_raw_text_and_retries_without_duplicates():
    book = Book()
    store = sheet_storage.SheetStore(book)
    columns = ["timestamp", "comment"]
    row = {"timestamp": "2026-12-28T10:00:00+00:00", "comment": "=not_a_formula()"}
    store.append("feedback", columns, row, record_id="stable-id")
    store.append("feedback", columns, row, record_id="stable-id")
    assert book.tabs["feedback"].rows == [columns + ["record_id"], ["2026-12-28T15:30:00+05:30", row["comment"], "stable-id"]]
    assert book.tabs["feedback"].options == [{"value_input_option": "RAW"}]
    assert store.read("feedback", columns)[0]["comment"] == "=not_a_formula()"


def test_mismatched_headers_are_rejected_without_overwriting_data():
    tab = Tab(["existing", "columns"])
    store = sheet_storage.SheetStore(Book(tab))
    with pytest.raises(ValueError):
        store.append("feedback", ["comment"], {"comment": "hello"})
    assert tab.rows == [["existing", "columns"]]


def test_historical_metadata_columns_preserve_live_feedback_writes():
    tab = Tab(["timestamp", "comment", "record_id", "source", "data_notes"])
    store = sheet_storage.SheetStore(Book(tab))
    store.append("feedback", ["timestamp", "comment"],
                 {"timestamp": "2026-12-28T10:00:00+00:00", "comment": "New response"},
                 record_id="live-id")
    assert tab.rows[1] == ["2026-12-28T15:30:00+05:30", "New response", "live-id"]
    assert tab.rows[0][-2:] == ["source", "data_notes"]
    assert store.read("feedback", ["timestamp", "comment"])[0]["record_id"] == "live-id"


def test_cloud_failure_is_not_reported_as_saved_or_silently_written_locally(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(feedback.st, "session_state", {})
    monkeypatch.setattr(feedback.sheet_storage, "settings", lambda: {"backend": "google_sheets"})

    def fail(config):
        raise RuntimeError("secret-containing upstream message")

    monkeypatch.setattr(feedback.sheet_storage, "configured_store", fail)
    path = tmp_path / "feedback.csv"
    assert feedback._append(str(path), ["comment"], {"comment": "hello"}) is False
    assert not path.exists()
    assert "secret-containing" not in feedback.st.session_state["xl_storage_error"]
    assert "Storage write failed (RuntimeError)" in caplog.text
    assert "secret-containing" not in caplog.text


def test_cloud_write_and_read_use_the_remote_tabs(monkeypatch):
    monkeypatch.setattr(feedback.st, "session_state", {})
    store = sheet_storage.SheetStore(Book())
    monkeypatch.setattr(feedback.sheet_storage, "settings", lambda: {"backend": "google_sheets"})
    monkeypatch.setattr(feedback.sheet_storage, "configured_store", lambda config: store)
    row = dict(zip(feedback.EVENT_COLS, ["2026-12-28T10:00:00+00:00", "sid", "quiz_answer", '{"correct":true}']))
    assert feedback._append(feedback.EVENTS_CSV, feedback.EVENT_COLS, row)
    frame = feedback._read(feedback.EVENTS_CSV, feedback.EVENT_COLS)
    assert frame.iloc[0]["detail"] == '{"correct":true}'
    assert frame.iloc[0]["record_id"]
    assert frame.iloc[0]["timestamp"] == "2026-12-28T15:30:00+05:30"


def test_failed_feedback_form_can_retry_same_submission(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(feedback.sheet_storage, "settings", lambda: {"backend": "google_sheets"})
    store = sheet_storage.SheetStore(Book())
    attempts = []

    def connect(config):
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("temporary outage")
        return store

    monkeypatch.setattr(feedback.sheet_storage, "configured_store", connect)
    at = AppTest.from_string("from feedback import feedback_form\nfeedback_form()", default_timeout=20).run()
    at.selectbox[0].set_value("Dental student")
    for radio in at.radio:
        radio.set_value(4)
    at.text_area[0].set_value("Test comment")
    at.button[0].click().run()
    assert not at.exception and len(at.error) == 1
    submission = at.session_state.xl_feedback_submission.copy()
    assert not at.session_state.filtered_state.get("xl_fb_done")
    at.button[0].click().run()
    assert not at.exception and at.session_state.xl_fb_done
    assert at.session_state.xl_feedback_submission == submission
    assert len(store.read("feedback", feedback.FEEDBACK_COLS)) == 1

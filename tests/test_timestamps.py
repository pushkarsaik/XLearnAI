import csv
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import feedback
from timestamps import IST, as_ist_timestamp


@pytest.mark.parametrize("source,expected", [
    ("2026-12-28T15:08:15+00:00", "2026-12-28T20:38:15+05:30"),
    ("2026-12-28T21:45:00Z", "2026-12-29T03:15:00+05:30"),
    ("2026-12-28T20:38:15+05:30", "2026-12-28T20:38:15+05:30"),
    ("2026-12-28T15:08:15.123456+00:00", "2026-12-28T20:38:15.123456+05:30"),
])
def test_conversion_preserves_the_instant_and_is_idempotent(source, expected):
    converted = as_ist_timestamp(source)
    assert converted == expected
    assert datetime.fromisoformat(converted) == datetime.fromisoformat(source)
    assert as_ist_timestamp(converted) == converted


def test_naive_timestamp_is_not_guessed():
    with pytest.raises(ValueError, match="timezone"):
        as_ist_timestamp("2026-12-28T15:08:15")


def test_new_timestamp_uses_ist(monkeypatch):
    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 28, 15, 8, 15, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(feedback, "datetime", FixedDatetime)
    assert feedback._now() == "2026-12-28T20:38:15+05:30"


def test_local_records_normalize_a_pending_utc_submission(tmp_path, monkeypatch):
    monkeypatch.setattr(feedback.st, "session_state", {})
    monkeypatch.setattr(feedback.sheet_storage, "settings", lambda: {"backend": "local"})
    monkeypatch.setattr(feedback, "LOG_DIR", str(tmp_path))
    path = tmp_path / "feedback.csv"
    assert feedback._append(str(path), ["timestamp", "ease_of_use"],
                            {"timestamp": "2026-12-28T15:08:15+00:00", "ease_of_use": 5})
    row = next(csv.DictReader(path.open(newline="", encoding="utf-8")))
    assert row == {"timestamp": "2026-12-28T20:38:15+05:30", "ease_of_use": "5"}

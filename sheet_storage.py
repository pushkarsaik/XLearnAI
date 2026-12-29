"""Private Google Sheets storage, configured only through Streamlit secrets."""
import threading
import uuid

import streamlit as st
from timestamps import as_ist_timestamp

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


def settings():
    try:
        config = dict(st.secrets.get("storage", {}))
    except FileNotFoundError:
        return {"backend": "local"}
    backend = config.get("backend", "local")
    if backend not in ("local", "google_sheets"):
        raise ValueError("Unsupported storage backend")
    return {**config, "backend": backend}


class SheetStore:
    def __init__(self, workbook):
        self.workbook = workbook
        self.lock = threading.RLock()
        self.tabs = {}

    def worksheet(self, title, columns):
        import gspread

        expected = list(columns) + ["record_id"]
        if title not in self.tabs:
            try:
                tab = self.workbook.worksheet(title)
            except gspread.WorksheetNotFound:
                tab = self.workbook.add_worksheet(title=title, rows=1000, cols=len(expected))
            header = tab.row_values(1)
            if not header:
                tab.update(range_name="A1", values=[expected], value_input_option="RAW")
            elif header[:len(expected)] != expected or len(set(header)) != len(header):
                raise ValueError("Worksheet columns do not match the configured schema")
            self.tabs[title] = tab
        return self.tabs[title]

    def append(self, title, columns, row, record_id=None):
        with self.lock:
            if row.get("timestamp"):
                row = {**row, "timestamp": as_ist_timestamp(row["timestamp"])}
            tab = self.worksheet(title, columns)
            # A stable feedback ID makes a retry safe after an ambiguous timeout.
            # This app targets one Streamlit process; Sheets is not a transactional DB.
            if record_id is not None and record_id in tab.col_values(len(columns) + 1):
                return
            values = [row.get(col, "") for col in columns]
            values = ["" if value is None else value for value in values]
            tab.append_row(values + [record_id or uuid.uuid4().hex], value_input_option="RAW")

    def read(self, title, columns):
        with self.lock:
            tab = self.worksheet(title, columns)
            rows = tab.get_all_values()
            return [dict(zip(rows[0], row)) for row in rows[1:]] if rows else []


@st.cache_resource(show_spinner=False)
def connect(spreadsheet_id, credentials):
    import gspread

    client = gspread.service_account_from_dict(credentials, scopes=SCOPES)
    client.set_timeout((5, 10))
    return SheetStore(client.open_by_key(spreadsheet_id))


def configured_store(config=None):
    config = settings() if config is None else config
    spreadsheet_id = str(config.get("spreadsheet_id", "")).strip()
    if not spreadsheet_id:
        raise ValueError("Missing Google Sheets spreadsheet ID")
    credentials = dict(st.secrets["gcp_service_account"])
    return connect(spreadsheet_id, credentials)

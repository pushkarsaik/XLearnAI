# Streamlit Community Cloud with private Google Sheets

Deploy `app.py` with Python **3.13** in Advanced settings. `runtime.txt` documents
the local version; Community Cloud's Python selector controls its runtime.
Install dependencies from `requirements.txt`.

Streamlit 1.57.0 is paired with the tested Starlette 1.1.0. A fresh cloud install
otherwise resolves a newer Starlette whose response protocol is incompatible
with this Streamlit media middleware, breaking images and static-file responses.
Run `tests/test_media_delivery.py` when upgrading either server package; it checks
header ordering and complete image delivery with and without gzip, including
responses large enough to stream in several chunks.

## Create the storage connection

1. Create a private Google spreadsheet named **XLearnAI Feedback** in your own account.
2. In Google Cloud, select/create a project and enable **Google Sheets API**.
3. Create a service account for this app. It does not need a project-wide Editor
   role or access to your whole Drive. Create/download its JSON key.
4. Share only the new spreadsheet with that service account's `client_email`
   as **Editor**, because this app appends rows.
5. Copy `.streamlit/secrets.toml.example` into Streamlit Cloud's **Secrets**.
   Replace the sheet ID and service account fields with your actual values.
   Choose a private `ADMIN_PASSWORD` yourself. Do not put actual credentials in Git.
6. The app creates the `events` and `feedback` tabs and headers automatically.
   Use a dedicated new spreadsheet; existing mismatched headers are rejected.

Only the Sheets API scope is requested. The app stores anonymous session IDs,
timestamps, quiz/prediction events, ratings and written feedback. It does not
upload X-ray images. User text is appended as RAW values, not formulas.
All new record timestamps use Indian Standard Time with an explicit `+05:30`
offset. Converting existing UTC timestamps changes their displayed timezone,
not the actual submission instant. The Google spreadsheet timezone is also set
to `Asia/Kolkata`.

## Publish

At https://share.streamlit.io/ create an app from `pushkarsaik/XLearnAI`, select
the branch containing this deployment change, set the main file to `app.py`,
select Python 3.13, enter the secrets, and deploy.

The models and `cases/` are already included in the repository. No training job
is run during startup. Google credentials and previous local test logs are not
required in the public repository.

## Verify

- Submit a real feedback response, then confirm the row in the `feedback` tab.
- Start and finish a quiz, then check the `events` tab.
- Check a 30-second timeout and the dental track.
- Open `?admin=1`, enter your admin password, and inspect/download the cloud data.
- Reboot the app and confirm the same rows remain in the Google Sheet.

Cloud mode acknowledges feedback only after the Sheet write succeeds. If a
request fails, the form retains the responses and offers resubmission. A stable
record ID avoids adding the same submission twice after a write that succeeded
but whose response was lost. This is designed for one Streamlit process, not a
transactional, multi-server database. Event-write failures never block quiz
navigation. Connection/read failures appear in the admin panel; failed writes
are reported in server logs without including upstream exception messages or
credentials. Usage events can be lost during an outage; feedback is never
acknowledged until its write is confirmed.

Without `[storage] backend = "google_sheets"`, local development continues to
use `logs/events.csv` and `logs/feedback.csv`. There is no automatic silent
fallback to temporary local files when cloud storage is configured.

Historical local CSV files are not imported automatically. Importing them is a
separate task; original timestamps and data-quality notes must be preserved.

References: [Streamlit deployment](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy),
[private Sheets](https://docs.streamlit.io/develop/tutorials/databases/private-gsheet),
[gspread authentication](https://docs.gspread.org/en/latest/oauth2.html).

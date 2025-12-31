# Vocabulary App

Simple Flask app to track learned and unlearned words from a URL list.

## Run (Windows)
1. Create and activate a virtual environment.
2. Install dependencies: `pip install -r requirements.txt`.
3. Start: `python app.py` (or run `run_app.bat`).

## Data
- The app reads URLs from `urls.json` and stores words in `vocabulary.db`.
- `vocabulary.db` is ignored from git so your local progress stays private.

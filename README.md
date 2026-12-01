# ASHA Voice Register

A voice-first home-visit register built for ASHA (Accredited Social Health Activist) workers in Tamil Nadu. A worker speaks a single sentence in **Tamil**, **Tanglish**, or **English**, and the app extracts a structured visit record, reads it back for spoken confirmation, flags high-risk cases, and generates the next-day follow-up summary.

Built for the **Scaler x Wispr "India Runs on Voice" Hackathon**.

---

## Key Features

- **Zero-Key Rule-Based Extractor (`main.py`):** Works completely out of the box with no API keys or `.env` file. Handles Tamil/Tanglish (`லக்ஷ்மி ஏழு மாதம் பிபி 150 பை 100`, `Lakshmi ezhu maasam pregnant BP normal`), Hindi/Hinglish (`लक्ष्मी सात महीने गर्भवती बीपी 150 बटा 100`), Kannada/Kanglish (`ಲಕ್ಷ್ಮಿ ಏಳು ತಿಂಗಳು ಗರ್ಭಿಣಿ ಬಿಪಿ 150 ಬೈ 100`), and English (`BP one twenty by eighty`).
- **Optional AI Mode (`ai_parse.py`):** If `OPENAI_API_KEY` is configured, workers can toggle to LLM-assisted parsing; otherwise the UI clearly displays `AI Mode (key not set)` and runs in Rule-Based mode.
- **Multi-Mode Spoken Read-back (TTS):** Supports **Auto (Tamil / English)**, **Tamil (`ta-IN`)**, **Hindi (`hi-IN`)**, **Hinglish (`en-IN`)**, **Kannada (`kn-IN`)**, **Kanglish (`en-IN`)**, **English (`en-IN`)**, **Tanglish (`en-IN`)**, and **Muted** in Settings.
- **Safety & Disambiguation:**
  - Fuzzy patient matches (e.g., `Meenu` vs. `Meena`) never silently merge — the app asks whether it is the existing patient or a new patient.
  - Duplicate first names (e.g., `Lakshmi K` and `Lakshmi S`) are disambiguated by surname initial or pregnancy month.
  - Invalid or incomplete blood pressure readings (e.g., `120/480`, `80/120`, `150 by`) are flagged as unclear rather than guessed.
  - Nothing is saved until the worker confirms (`yes` / `aama` / `seri`), and retries are deduplicated via `client_request_id`.
- **Clinical & Privacy Demo Rules:**
  - High-risk BP red flag (`>= 140/90` or `"high"`).
  - Time-advancing pregnancy month estimation (`estimated_months`, capped at 10) updated on each confirmed pregnant visit.
  - TB follow-up tracking (`taken` / `missed`, symptom capture, consecutive-miss red flag) with privacy-preserving labels (avoids printing `"TB"` next to patient names in summaries and visit tables).

---

## Quick Start (Docker — Recommended)

Starts the app and persistent SQLite storage (`/data/asha.db`) with one command, **no `.env` or API keys required**:

```bash
docker compose up -d --build
```

Open **[http://localhost:3000](http://localhost:3000)** in Chrome or Edge.

> **Note on Microphone Access & System Voices:**
> - Browser speech recognition (Web Speech API) requires `http://localhost` or **HTTPS**. A typing box is also available in any browser.
> - Spoken read-back in **Tamil (`ta-IN`)**, **Kannada (`kn-IN`)**, or **Hindi (`hi-IN`)** uses your OS/browser's installed TTS voices. If a language voice is missing on your system (you see a *"no browser voice detected"* toast and hear silence), install that language's **Text-to-speech** pack in your OS settings (e.g., **Windows Settings → Time & language → Language & region → Add a language**), use **Microsoft Edge** (which includes online natural voices), or switch TTS to **Tanglish / Kanglish / Hinglish (`en-IN`)**.

---

## Local Development (Without Docker)

Requires Python 3.12+:

```bash
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 3000
```

Run the automated test suite (51 checks covering parsing, conversation flow, DB persistence, and safety rules):

```bash
python test_parse.py
```

---

## Environment Variables

The app starts cleanly without a `.env` file. See [`.env.example`](.env.example) for optional settings:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DB_PATH` | OS temp dir (`/data/asha.db` in Docker Compose) | SQLite database file path. Leave unset in `.env` when using `docker compose`. |
| `OPENAI_API_KEY` | *(unset)* | Optional. Enables AI Mode toggle in the UI. |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Optional OpenAI-compatible endpoint. |
| `OPENAI_MODEL` | `gpt-4o-mini` | Optional model name for AI Mode. |

---

## Core Voice Flow & Sample Inputs

1. **Speak or type** a visit sentence:
   - Tamil: `லக்ஷ்மி ஏழு மாதம் பிபி 150 பை 100`
   - Tanglish: `Lakshmi ezhu maasam pregnant BP normal`
   - Spoken BP words: `Lakshmi S nalu madham BP one twenty by eighty`
   - Fuzzy name check: `Meenu newborn`
   - TB follow-up: `Murugan cough, medicine eduthaan`
2. **Guided follow-up** asks one missing/unclear field at a time (`iron`, `tt`, `dose`, etc.).
3. **Read-back & confirmation** speaks the extracted record; say `yes` / `aama` to save or `no` / `illa, <correction>` to edit a single field.
4. **End-of-day summary** (`/api/summary`) lists tomorrow's scheduled visits and urgent red-flag cases.

---

## API Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Health check (`{"ok": true}`) |
| `POST` | `/api/parse` | Rule-based Tamil/Tanglish/English visit extractor |
| `POST` | `/api/visits` | Save confirmed visit (idempotent via `client_request_id`) |
| `GET` / `POST` | `/api/patients` | List patients (with `estimated_months`) or register a new patient |
| `GET` | `/api/visits` | List recent visit records |
| `GET` | `/api/summary` | Tomorrow's follow-up & urgent summary |
| `GET` / `POST` | `/api/ai_mode`, `/api/ai_parse` | Optional LLM mode status and parser |

---

## Limitations & Clinical Disclaimer

<!-- All TB rules need verification against the national TB programme guidance and clinical sign-off before real use. -->
- **Demo Clinical Rules:** The `140/90` BP threshold, visit-gap intervals (1 / 7 / 14 / 30 days), and TB follow-up rules are simplified demo values and are **not** clinical guidance; they require clinical sign-off against national programme guidelines before real-world use.
- **Speech Recognition:** Uses the browser's built-in Web Speech API; accuracy in noisy field conditions has not been benchmarked with real ASHA workers.
- **Scope:** Single-tenant demo with no user authentication or offline sync queue.

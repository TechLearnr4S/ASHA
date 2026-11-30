# ASHA Voice Register — Complete Project Summary

> Built for the Scaler x Wispr "India Runs on Voice" hackathon.  
> **Goal:** Speak a home visit in Tamil, Tanglish, or English; get a confirmed, structured record with next-visit scheduling and BP red-flagging.

---

## 1. Repository Structure

```
asha-voice-register/
├── .env.example          # Optional environment config (no API keys needed)
├── Dockerfile            # Python container image
├── docker-compose.yml    # Exposes service on port 3000
├── requirements.txt      # fastapi==0.115.0, uvicorn==0.30.6
├── README.md             # Quickstart, core flow, failure handling, limits
├── main.py               # FastAPI backend, SQLite DB, rule-based NLP extractor
├── test_parse.py         # Unit tests for extractor and business rules
└── static/
    └── index.html        # Single-page UI (Web Speech API + typing/chips fallback)
```

---

## 2. Tech Stack & Runtime

- **Backend:** FastAPI (`0.115.0`) + Uvicorn (`0.30.6`)
- **Database:** SQLite (`DB_PATH` env var, defaults to `/tmp/asha.db`)
- **Frontend:** Vanilla HTML/CSS/JS using browser **Web Speech API** (`SpeechRecognition` / `webkitSpeechRecognition` for ASR, `speechSynthesis` for TTS)
- **Run:** `docker compose up --build` → open `http://localhost:3000` in Chrome/Edge (mic requires `localhost` or HTTPS; typing box works in any browser).

---

## 3. Database Schema & Seed Data (`main.py`)

### Tables
- **`patients`**: `id INTEGER PRIMARY KEY`, `name TEXT`, `category TEXT`, `months INT`
- **`visits`**: `id INTEGER PRIMARY KEY AUTOINCREMENT`, `patient TEXT`, `category TEXT`, `months INT`, `bp_sys INT`, `bp_dia INT`, `bp_status TEXT`, `action TEXT`, `next_visit TEXT`, `red_flag INT`

### Initial Seed Data (when `patients` is empty)
- Patients: `("Lakshmi K", "pregnant", 7)`, `("Lakshmi S", "pregnant", 4)`, `("Meena", "newborn", 0)`
- Visits:
  - `Meena` (`newborn`, `0` months, `bp_status="normal"`, `next_visit=tomorrow`, `red_flag=0`)
  - `Lakshmi S` (`pregnant`, `4` months, `150/100`, `next_visit=tomorrow`, `red_flag=1`)

---

## 4. Rule-Based Multilingual Extractor (`parse(text, base=None)` in `main.py`)

Supports **Tamil script**, **Tanglish**, and **English** without any external LLM/API:

- **Tokenization (`toks`):** Lowercases text, maps `TA_NAMES` (`லக்ஷ்மி`/`லட்சுமி` → `lakshmi`, `மீனா` → `meena`), strips `[,.!?]`, splits on whitespace.
- **Months:** Detects numbers (`NUM` dict: digits, English `one`–`ten`, Tanglish `onru`/`ondru`–`pathu`, Tamil `ஒன்று`–`பத்து`) immediately before a month keyword (`MONTH_W`: `madham`, `maadham`, `masam`, `month`, `months`, `மாதம்`, `மாதங்கள்`).
- **Patient Resolution:**
  1. Fuzzy-matches first name against `patients` using `difflib.SequenceMatcher` (threshold `>= 0.75`, keeping candidates within `0.05` of top score).
  2. If multiple candidates match (e.g., `Lakshmi K` and `Lakshmi S`), disambiguates by surname letter in tokens, then by spoken `months`. If still > 1, returns `ambiguous` list.
  3. If no first name matched and `base["patient"]` is empty, checks if a bare surname letter (e.g., `"K"`) uniquely identifies a patient.
- **Category:** Inherits from matched patient; switches to `"newborn"` if `"newborn"`, `"baby"`, `"kulandhai"`, or `"குழந்தை"` appears.
- **Blood Pressure:**
  - Numeric: regex `(\d{2,3})\s*(?:/|by|bai|பை)\s*(\d{2,3})` → sets `bp_sys`, `bp_dia`.
  - Qualitative: `"normal"`/`"sariyaa"`/`"இயல்பு"` → `bp_status="normal"`; `"high"`/`"adhigam"`/`"அதிகம்"` → `bp_status="high"`.
- **Actions (`ACTS`):** Comma-joined matches for `iron` (`iron`, `ஐரன்`, `இரும்பு`), `tt` (`tt`, `injection`, `ஊசி`), `referred` (`refer`, `பரிந்துரை`).
- **Missing Fields & Read-back:**
  - Checks `patient` (if not `ambiguous`), `months` (if `pregnant`), `bp` (if `pregnant` and neither `bp_sys` nor `bp_status` is set).
  - If no `missing` and no `ambiguous`, generates bilingual `say` array: `[tamil_readback, english_readback]`.

---

## 5. API Endpoints (`main.py`)

| Method | Path | Request / Response |
| :--- | :--- | :--- |
| `GET` | `/health` | Returns `{"ok": true}` |
| `POST` | `/api/parse` | Body: `{"transcript": str, "base": dict \| null}` → Returns `{"record", "confidence", "missing", "ambiguous", "say"}` |
| `POST` | `/api/visits` | Body: `{"record": dict}` → Computes `gap_days` (`7` newborn, `14` pregnant ≥7m, `30` otherwise), `next_visit` (ISO date), `red_flag` (`bp_sys >= 140` or `bp_dia >= 90` or `bp_status == "high"`), inserts into `visits`, returns `{"next_visit", "gap_days", "red_flag"}` |
| `GET` | `/api/visits` | Returns last 20 rows from `visits` ordered by `id DESC` |
| `GET` | `/api/summary` | Queries latest visit per patient where `next_visit <= tomorrow`; returns `{"say": [ta, en], "names": [...], "urgent": [...]}` |
| `GET` | `/` | Serves `static/index.html` |

---

## 6. Frontend Voice & Fallback Flow (`static/index.html`)

- **States:** `idle` → `record` → `confirm`
- **Voice Loop:**
  - Uses `SpeechRecognition` (`ta-IN` or `en-IN`) with `interimResults = true`.
  - **Low ASR confidence (`< 0.6`)** or **silence (`onend` without result):** retries up to 2 times with Tamil/English TTS prompts, then falls back to typing box or chips.
  - **Ambiguous patient:** renders clickable `.chip` buttons and speaks options.
  - **Missing fields:** asks one question at a time (`patient` → `months` → `bp`).
  - **Confirmation:** reads back record in Tamil (if Tamil TTS voice available) or English.
    - `YES` (`/yes|yeah|ok|correct|aama|ama|seri|sari|ஆம்|சரி/i`) → calls `POST /api/visits` and refreshes list.
    - `NO` (`/no|illa|illai|vendam|இல்லை|வேண்டாம்/i`) → if digits present, re-parses correction against `base` `rec`; otherwise prompts for correction.

---

## 7. Tests (`test_parse.py`)

Run with `python test_parse.py` (uses `/tmp/asha_test.db`, no server needed):
1. Tanglish sentence (`"Lakshmi, ezhu madham, BP normal, iron tablet kuduthen"`) → `Lakshmi K`, `bp_status="normal"`, `action="iron"`, bilingual `say`.
2. Tamil script (`"லக்ஷ்மி ஏழு மாதம் bp 150 by 100"`) → `Lakshmi K`, `bp_sys=150`.
3. Ambiguous name (`"Lakshmi BP 120/80"`) → `ambiguous=["Lakshmi K", "Lakshmi S"]`, `say=None`; follow-up `"K"` resolves to `Lakshmi K`.
4. Missing BP (`"Lakshmi S, nalu madham"`) → `missing=["bp"]`.
5. Partial correction (`"illa BP 150 by 100"` with `base`) → updates `bp_sys=150` while preserving `action="iron"`.
6. Business rules → `150/100` sets `red_flag=True`, `7` months pregnant sets `gap_days=14`, `newborn` sets `gap_days=7` and `red_flag=False`.

---

## 8. Known Limitations

- Rule-based extractor with hardcoded vocabularies (`TA_NAMES`, `NUM`, `ACTS`); not an LLM.
- Web Speech API accuracy on noisy Tamil-English audio is untested with real ASHA workers.
- No authentication, no offline sync queue, and demo-only clinical thresholds (`140/90` BP flag and visit gaps).

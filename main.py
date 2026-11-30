"""ASHA Voice Register: speak a home visit, get a confirmed structured record.
Rule-based Tamil/Tanglish/English extractor + optional LLM AI parser."""
import datetime as dt
import difflib
import os
import re
import sqlite3
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from ai_parse import ai_parse

DB = os.getenv("DB_PATH", "/tmp/asha.db")
app = FastAPI(title="ASHA Voice Register")
today = dt.date.today


def db():
    db_dir = os.path.dirname(DB)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init():
    c = db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS patients(id INTEGER PRIMARY KEY, name TEXT, category TEXT, months INT);
    CREATE TABLE IF NOT EXISTS visits(id INTEGER PRIMARY KEY AUTOINCREMENT, patient TEXT, category TEXT,
      months INT, bp_sys INT, bp_dia INT, bp_status TEXT, action TEXT, next_visit TEXT, red_flag INT);""")
    if not c.execute("SELECT 1 FROM patients").fetchone():
        c.executemany(
            "INSERT INTO patients(name,category,months) VALUES(?,?,?)",
            [("Lakshmi K", "pregnant", 7), ("Lakshmi S", "pregnant", 4), ("Meena", "newborn", 0)],
        )
        t = (today() + dt.timedelta(days=1)).isoformat()
        c.executemany(
            "INSERT INTO visits(patient,category,months,bp_sys,bp_dia,bp_status,action,next_visit,red_flag)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            [
                ("Meena", "newborn", 0, None, None, "normal", "", t, 0),
                ("Lakshmi S", "pregnant", 4, 150, 100, "high", "", t, 1),
            ],
        )
    for col_sql in (
        "ALTER TABLE visits ADD COLUMN visit_date TEXT",
        "ALTER TABLE visits ADD COLUMN request_id TEXT",
    ):
        try:
            c.execute(col_sql)
        except sqlite3.OperationalError:
            pass
    c.execute("UPDATE visits SET visit_date=? WHERE visit_date IS NULL", (today().isoformat(),))
    c.commit()
    c.close()


init()

NUM = {
    "zero": 0, "onru": 1, "ondru": 1, "onnu": 1, "irandu": 2, "rendu": 2,
    "moonru": 3, "munru": 3, "moonu": 3, "naalu": 4, "nalu": 4, "naangu": 4,
    "ainthu": 5, "aindhu": 5, "anju": 5, "aaru": 6, "aru": 6, "ezhu": 7, "elu": 7,
    "ettu": 8, "onbathu": 9, "onbadhu": 9, "pathu": 10, "paththu": 10,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "ஒன்று": 1, "ஒண்ணு": 1, "இரண்டு": 2, "ரெண்டு": 2, "மூன்று": 3, "மூணு": 3,
    "நான்கு": 4, "நாலு": 4, "ஐந்து": 5, "அஞ்சு": 5, "ஆறு": 6, "ஏழு": 7,
    "எட்டு": 8, "ஒன்பது": 9, "பத்து": 10,
}

# Exact Tamil script -> normalized English/Tanglish equivalents
TA_PHRASES = [
    ("லக்ஷ்மி", "lakshmi"),
    ("லட்சுமி", "lakshmi"),
    ("மீனா", "meena"),
    ("பிரியா", "priya"),
    ("கவிதா", "kavitha"),
    ("பிறந்த குழந்தை", "newborn"),
    ("குழந்தை", "newborn"),
    ("நியூபார்ன்", "newborn"),
    ("பேபி", "newborn"),
    ("கர்ப்பிணி", "pregnant"),
    ("கர்ப்பம்", "pregnant"),
    ("பிரக்னன்ட்", "pregnant"),
    ("பிரக்னன்சி", "pregnant"),
    ("மாதங்கள்", "months"),
    ("மாதம்", "months"),
    ("மாசம்", "months"),
    ("மந்த்ஸ்", "months"),
    ("மந்த்", "months"),
    ("ரத்த அழுத்தம்", "bp"),
    ("பி.பி", "bp"),
    ("பிபி", "bp"),
    ("ஓவர்", "over"),
    ("பை", "by"),
    ("நார்மல்", "normal"),
    ("இயல்பு", "normal"),
    ("சாதாரண", "normal"),
    ("ஹை", "high"),
    ("அதிகம்", "high"),
    ("இரும்புச் சத்து", "iron"),
    ("இரும்பு", "iron"),
    ("அயர்ன்", "iron"),
    ("ஐரன்", "iron"),
    ("மாத்திரை", "tablet"),
    ("டேப்லெட்ஸ்", "tablets"),
    ("டேப்லெட்", "tablet"),
    ("டி.டி", "tt"),
    ("டிடி", "tt"),
    ("இன்ஜெக்ஷன்", "injection"),
    ("ஊசி", "injection"),
    ("பரிந்துரை", "referred"),
    ("ரெஃபர்", "referred"),
    ("ரெபர்", "referred"),
    ("பெயர்", "name"),
    ("சரியான", "normal"),
    ("சரியா", "normal"),
    ("ஆமாம்", "yes"),
    ("ஆமா", "yes"),
    ("ஆம்", "yes"),
    ("எஸ்", "yes"),
    ("யெஸ்", "yes"),
    ("சரி", "yes"),
    ("இல்லை", "no"),
    ("இல்ல", "no"),
    ("வேண்டாம்", "no"),
    ("நோ", "no"),
]

MONTH_W = {"madham", "maadham", "masam", "month", "months", "மாதம்", "மாதங்கள்"}
ACTS = [
    ("iron", ("iron", "folic", "ஐரன்", "இரும்பு"), "iron tablets", "இரும்புச் சத்து மாத்திரை"),
    ("tt", ("tt", "tetanus", "injection", "ஊசி"), "TT injection", "TT ஊசி"),
    ("referred", ("refer", "referred", "referral", "பரிந்துரை"), "referral", "பரிந்துரை"),
]

YES_WORDS = {"yes", "yeah", "yep", "yup", "ok", "okay", "correct", "aama", "ama", "aamam", "aamaam", "seri", "sari", "haan"}
NO_WORDS = {"no", "nope", "illa", "illai", "vendam"}

NAME_STOPWORDS = {
    "register", "add", "create", "new", "patient", "patients", "named", "called", "name",
    "peyar", "a", "an", "the", "is", "are", "was", "were", "am", "she", "he", "her", "his",
    "they", "it", "this", "that", "for", "of", "to", "in", "at", "with", "and", "or",
    "pregnant", "pregnancy", "garbham", "karppam", "newborn", "baby", "kulandhai", "kuzhandhai",
    "month", "months", "madham", "maadham", "masam", "bp", "blood", "pressure", "over", "by",
    "bai", "on", "kku", "normal", "sariyaa", "high", "adhigam", "low", "iron", "tablet",
    "tablets", "folic", "tt", "tetanus", "injection", "refer", "referred", "referral",
    "takes", "taking", "take", "has", "have", "had", "received", "receive", "got", "given",
    "give", "kuduthen", "potachu", "saapdu", "yes", "yeah", "yep", "yup", "ok", "okay",
    "correct", "aama", "ama", "aamam", "aamaam", "seri", "sari", "no", "nope", "illa",
    "illai", "vendam", "please", "record", "visit", "check", "today", "status",
}


def normalize_text(text: str) -> str:
    t = text.lower()
    # Replace Tamil/English attached separators safely around digits
    t = re.sub(r"(\d)\s*(?:க்கு|பை|ஓவர்|/|over|by|bai)\s*(\d)", r"\1 / \2", t)
    t = re.sub(r"(\d+)(மாதம்|மாதங்கள்|மாசம்|months?|madham|maadham|masam)\b", r"\1 \2", t)
    t = re.sub(r"[,.!?;:\"()]+", " ", t)
    for k, v in TA_PHRASES:
        if " " in k:
            t = t.replace(k, f" {v} ")
        else:
            t = re.sub(rf"(?<!\S){re.escape(k)}(?!\S)", f" {v} ", t)
    return " ".join(t.split())


def toks(text: str) -> list[str]:
    return normalize_text(text).split()


def num(w: str):
    return int(w) if w.isdigit() else NUM.get(w)


def _sync_actions(rec: dict):
    """Synchronize tri-state flags (iron, tt, referred) and comma-joined action string."""
    existing = {a.strip() for a in (rec.get("action") or "").split(",") if a.strip()}
    for k in ("iron", "tt", "referred"):
        if rec.get(k) is None and k in existing:
            rec[k] = True
    parts = [k for k in ("iron", "tt", "referred") if rec.get(k) is True]
    rec["action"] = ",".join(parts)


def _extract_new_patient_name(norm_text: str, raw_tokens: list[str], pending_field: str | None) -> str | None:
    """Extract a new patient name from explicit cues or a short answer when patient is requested."""
    patterns = [
        r"\b(?:patient\s+named|patient\s+called|named|called|name\s+is|name|peyar)\s+([a-z]+(?:\s+[a-z]{1,20})?)",
        r"\bnew\s+(?:pregnant|newborn)?\s*patient\s+([a-z]+(?:\s+[a-z]{1,20})?)",
    ]
    for pat in patterns:
        m = re.search(pat, norm_text)
        if m:
            words = []
            for w in m.group(1).split():
                if w in NAME_STOPWORDS or w in NUM or w.isdigit():
                    break
                words.append(w)
            if words:
                return " ".join(w.capitalize() for w in words)

    # Fallback: clean non-stopword candidate when registration/visit context or pending_field=="patient"
    has_visit_ctx = pending_field == "patient" or any(
        w in raw_tokens for w in ("register", "pregnant", "newborn", "months", "bp", "iron", "tt", "referred")
    )
    if has_visit_ctx:
        candidates = [
            w for w in raw_tokens
            if w.isalpha() and len(w) >= 2 and w not in NAME_STOPWORDS and w not in NUM
        ]
        if candidates:
            # Keep first word + optional single-letter surname initial if adjacent
            idx = raw_tokens.index(candidates[0])
            name_parts = [candidates[0]]
            if idx + 1 < len(raw_tokens) and len(raw_tokens[idx + 1]) == 1 and raw_tokens[idx + 1].isalpha() and raw_tokens[idx + 1] not in NAME_STOPWORDS:
                name_parts.append(raw_tokens[idx + 1])
            return " ".join(w.capitalize() for w in name_parts)
    return None


def _bp_status_for(sys_val: int, dia_val: int) -> str:
    return "high" if (sys_val >= 140 or dia_val >= 90) else "normal"


def _valid_bp(sys_val: int, dia_val: int) -> bool:
    return 60 <= sys_val <= 260 and 30 <= dia_val <= 160 and sys_val > dia_val


def readback(r: dict) -> list[str]:
    if r.get("bp_sys") is not None and r.get("bp_dia") is not None:
        st = r.get("bp_status")
        bp = f"{r['bp_sys']}/{r['bp_dia']}" + (f" ({st})" if st else "")
    else:
        bp = r.get("bp_status") or ""
    bp_part = f", BP {bp}" if bp else ""
    who = f"{r['months']} months pregnant" if r.get("category") == "pregnant" else (r.get("category") or "")
    who_ta = f"{r['months']} மாதம் கர்ப்பம்" if r.get("category") == "pregnant" else "பிறந்த குழந்தை"
    acts = [a for a in ACTS if a[0] in (r.get("action") or "").split(",")]
    en = f"{r['patient']}, {who}{bp_part}" + "".join(", " + a[2] for a in acts) + ". Is this correct?"
    ta = f"{r['patient']}, {who_ta}{bp_part}" + "".join(", " + a[3] for a in acts) + ". இது சரியா?"
    return [ta, en]


def _question_for(field: str, rec: dict) -> list[str]:
    name = rec.get("patient") or "the patient"
    if field == "patient":
        return ["நோயாளியின் பெயர் என்ன?", "Who is the patient?"]
    if field == "category":
        return [f"{name} கர்ப்பிணியா அல்லது பிறந்த குழந்தையா?", f"Is {name} pregnant or a newborn?"]
    if field == "months":
        if rec.get("patient"):
            return [f"{name} எத்தனை மாதம் கர்ப்பம்?", f"How many months pregnant is {name}?"]
        return ["எத்தனை மாதம் கர்ப்பம்?", "How many months pregnant?"]
    if field == "bp":
        return ["இரத்த அழுத்தம் (BP) எவ்வளவு?", "What is her blood pressure?"]
    if field == "iron":
        return ["இரும்புச் சத்து மாத்திரை சாப்பிடுகிறாரா?", "Is she taking iron tablets?"]
    if field == "tt":
        return ["TT ஊசி போட்டுக்கொண்டாரா?", "Has she received her TT injection?"]
    return ["தயவுசெய்து விவரங்களைச் சொல்லுங்கள்", "Please share the visit details."]


def parse(text: str, base=None, guided: bool = False, pending_field: str | None = None):
    base = base or {}
    norm = normalize_text(text)
    t = norm.split()
    raw = " ".join(t)

    rec = {
        k: base.get(k)
        for k in ("patient", "category", "months", "bp_sys", "bp_dia", "bp_status", "action", "iron", "tt", "referred")
    }
    _sync_actions(rec)
    conf, amb, unclear = {}, [], []

    has_yes = any(w in YES_WORDS for w in t)
    has_no = any(w in NO_WORDS for w in t)

    # 1. Extract months
    mo = None
    invalid_mo = None
    for i, w in enumerate(t):
        if w in MONTH_W and i > 0:
            val = num(t[i - 1])
            if val is not None:
                if 0 <= val <= 10:
                    mo = val
                else:
                    invalid_mo = t[i - 1]
    if mo is None and invalid_mo is None and pending_field == "months":
        for w in t:
            val = num(w)
            if val is not None:
                if 1 <= val <= 10:
                    mo = val
                else:
                    invalid_mo = w
                break

    if invalid_mo is not None:
        unclear.append({
            "field": "months",
            "heard": invalid_mo,
            "message_ta": f"மாதம் {invalid_mo} என்று கேட்டது. 1 முதல் 10 மாதத்திற்குள் சொல்லுங்கள்.",
            "message_en": f"I heard {invalid_mo} months. Please confirm pregnancy months (1 to 10).",
        })

    # 2. Extract patient (existing fuzzy match, else new patient extraction)
    c = db()
    patients = c.execute("SELECT * FROM patients").fetchall()
    c.close()

    scored = []
    search_tokens = [w for w in t if w not in NAME_STOPWORDS and not w.isdigit()]
    for p in patients:
        first = p["name"].split()[0].lower()
        s = max([difflib.SequenceMatcher(None, first, w).ratio() for w in search_tokens] or [0])
        if s >= 0.75:
            scored.append((s, p))

    if scored:
        top = max(s for s, _ in scored)
        cands = [p for s, p in scored if s >= top - 0.05]
        if len(cands) > 1:
            cands = (
                [p for p in cands if p["name"].split()[-1].lower() in t]
                or [p for p in cands if mo is not None and p["months"] == mo]
                or cands
            )
        if len(cands) == 1:
            p = cands[0]
            rec["patient"], rec["category"], conf["patient"] = p["name"], p["category"], round(top, 2)
            if rec["months"] is None or base.get("patient") != p["name"]:
                rec["months"] = p["months"]
        else:
            amb = [p["name"] for p in cands]
    elif not rec["patient"]:
        # Bare surname letter ("K") answering disambiguation
        tail = [
            p for p in patients
            if len(p["name"].split()) > 1 and p["name"].split()[-1].lower() in t
        ]
        if len(tail) == 1:
            rec["patient"], rec["category"], rec["months"] = tail[0]["name"], tail[0]["category"], tail[0]["months"]
            conf["patient"] = 1.0
        else:
            new_name = _extract_new_patient_name(raw, t, pending_field)
            if new_name:
                rec["patient"] = new_name
                conf["patient"] = 1.0

    # 3. Extract category and apply months
    if any(w in t for w in ("newborn", "baby", "kulandhai", "kuzhandhai")):
        rec["category"] = "newborn"
        if rec["months"] is None:
            rec["months"] = 0
    elif any(w in t for w in ("pregnant", "pregnancy", "garbham", "karppam")) or (
        pending_field == "category" and "pregnant" in t
    ):
        rec["category"] = "pregnant"

    if mo is not None:
        rec["months"] = mo
        conf["months"] = 1.0
        if rec["category"] is None and mo >= 1:
            rec["category"] = "pregnant"

    # 4. Extract Blood Pressure (never invent missing number or accept out-of-range e.g. 120/480)
    bp_match = re.search(r"\b(\d{2,3})\s*(?:/|by|bai|over|on|kku)\s*(\d{2,3})\b", raw)
    if not bp_match and ("bp" in t or pending_field == "bp"):
        bp_match = re.search(r"\b(?:bp\s+)?(\d{2,3})\s+(\d{2,3})\b", raw)

    if bp_match:
        sys_val, dia_val = int(bp_match[1]), int(bp_match[2])
        if _valid_bp(sys_val, dia_val):
            rec["bp_sys"] = sys_val
            rec["bp_dia"] = dia_val
            rec["bp_status"] = _bp_status_for(sys_val, dia_val)
            conf["bp"] = 1.0
        else:
            unclear.append({
                "field": "bp",
                "heard": f"{sys_val}/{dia_val}",
                "message_ta": f"BP {sys_val}/{dia_val} தெளிவாக இல்லை. சரியான BP அளவை மீண்டும் சொல்லுங்கள்.",
                "message_en": f"BP {sys_val}/{dia_val} looks invalid. Please repeat the blood pressure reading.",
            })
    else:
        incomplete_bp = re.search(r"\bbp\s+(\d{2,3})\b(?:\s*(?:/|by|bai|over|on|kku))?$", raw) or re.search(
            r"\b(\d{2,3})\s+(?:over|by|bai)\s*$", raw
        )
        if incomplete_bp:
            heard_bp = incomplete_bp.group(0)
            unclear.append({
                "field": "bp",
                "heard": heard_bp,
                "message_ta": f"BP {incomplete_bp.group(1)}... இரண்டாவது எண் என்ன?",
                "message_en": f"I heard {heard_bp}... what was the second BP number?",
            })
        elif any(w in t for w in ("normal", "sariyaa", "sariyana")):
            rec["bp_sys"] = rec["bp_dia"] = None
            rec["bp_status"] = "normal"
            conf["bp"] = 1.0
        elif any(w in t for w in ("high", "adhigam")):
            rec["bp_sys"] = rec["bp_dia"] = None
            rec["bp_status"] = "high"
            conf["bp"] = 1.0

    # 5. Extract Iron tablets, TT injection, and Referral
    def _extract_care(field: str, kw_regex: str):
        filler = r"(?:taking|taken|received|receive|getting|given|had|got|any|she|he|her|his|is|has|for)\s+"
        care_kws = r"iron|folic|tt|tetanus|injection|refer|referred|referral"
        if re.search(rf"\b(?:no|not|without|illa|illai)\s+(?:{filler}){{0,2}}(?:{kw_regex})\b", raw) or re.search(
            rf"\b(?:{kw_regex})(?:\s+(?:tablet|tablets|injection))?\s+(?:no(?!\s+(?:{care_kws})\b)|illa|illai)\b",
            raw,
        ):
            rec[field] = False
        elif re.search(rf"\b(?:{kw_regex})\b", raw):
            rec[field] = True

    _extract_care("iron", r"iron|folic")
    _extract_care("tt", r"tt|tetanus|injection")
    _extract_care("referred", r"refer|referred|referral")

    # Contextual YES / NO when responding directly to a pending care question
    if pending_field in ("iron", "tt", "referred") and rec.get(pending_field) is None:
        if has_no:
            rec[pending_field] = False
        elif has_yes:
            rec[pending_field] = True

    _sync_actions(rec)

    # 6. Compute missing fields
    missing = []
    if not rec["patient"] and not amb:
        missing.append("patient")
    if rec["category"] is None and not amb and rec["patient"]:
        missing.append("category")
    if rec["category"] == "pregnant" and rec["months"] is None and not any(u["field"] == "months" for u in unclear):
        missing.append("months")
    if (
        rec["category"] == "pregnant"
        and rec["bp_sys"] is None
        and rec["bp_status"] is None
        and not any(u["field"] == "bp" for u in unclear)
    ):
        missing.append("bp")

    if guided and rec["category"] == "pregnant":
        if rec["iron"] is None:
            missing.append("iron")
        if rec["tt"] is None:
            missing.append("tt")

    # Determine single next question / state
    question = None
    next_field = None
    conv_state = "awaiting_confirmation"
    if amb:
        conv_state = "awaiting_missing_field"
        next_field = "patient"
        opts = " / ".join(amb)
        question = [f"எந்த {amb[0].split()[0]}: {opts}?", f"Which one: {' or '.join(amb)}?"]
    elif unclear:
        conv_state = "awaiting_missing_field"
        next_field = unclear[0]["field"]
        question = [unclear[0]["message_ta"], unclear[0]["message_en"]]
    elif missing:
        conv_state = "awaiting_missing_field"
        next_field = missing[0]
        question = _question_for(next_field, rec)

    say = readback(rec) if (not missing and not amb and not unclear) else None
    return {
        "record": rec,
        "confidence": conf,
        "missing": missing,
        "ambiguous": amb,
        "unclear": unclear,
        "question": question,
        "next_field": next_field,
        "state": conv_state,
        "say": say,
    }


class ParseIn(BaseModel):
    transcript: str
    base: dict | None = None
    guided: bool = False
    pending_field: str | None = None


class VisitIn(BaseModel):
    record: dict
    client_request_id: str | None = None


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/api/parse")
def api_parse(p: ParseIn):
    return parse(p.transcript, p.base, guided=p.guided, pending_field=p.pending_field)


@app.post("/api/visits")
def save_visit(v: VisitIn):
    r = v.record
    patient_name = (r.get("patient") or "").strip()
    if not patient_name:
        raise HTTPException(status_code=400, detail="Patient name is required")

    category = r.get("category") or "pregnant"
    months = 0 if category == "newborn" else r.get("months")
    bp_sys = r.get("bp_sys")
    bp_dia = r.get("bp_dia")
    bp_status = r.get("bp_status")
    if bp_sys is not None and bp_dia is not None:
        if not _valid_bp(int(bp_sys), int(bp_dia)):
            raise HTTPException(status_code=400, detail="Invalid blood pressure values")
        bp_sys, bp_dia = int(bp_sys), int(bp_dia)
        bp_status = _bp_status_for(bp_sys, bp_dia)

    # Build normalized action string from either action string/list or booleans
    act_raw = r.get("action")
    if isinstance(act_raw, list):
        acts = [str(a).strip() for a in act_raw if str(a).strip()]
    else:
        acts = [a.strip() for a in str(act_raw or "").split(",") if a.strip()]
    for k in ("iron", "tt", "referred"):
        if r.get(k) is True and k not in acts:
            acts.append(k)
        elif r.get(k) is False and k in acts:
            acts.remove(k)
    action_str = ",".join(acts)

    gap = 7 if category == "newborn" else (14 if (months or 0) >= 7 else 30)  # demo rule
    nxt = (today() + dt.timedelta(days=gap)).isoformat()
    red = int((bp_sys or 0) >= 140 or (bp_dia or 0) >= 90 or bp_status == "high")

    c = db()
    try:
        # Idempotency check if client_request_id is provided
        if v.client_request_id:
            dup = c.execute(
                "SELECT next_visit, red_flag FROM visits WHERE request_id=?",
                (v.client_request_id,),
            ).fetchone()
            if dup:
                return {
                    "next_visit": dup["next_visit"],
                    "gap_days": gap,
                    "red_flag": bool(dup["red_flag"]),
                    "duplicate": True,
                }

        # Auto-register new patient if not already present (case-insensitive)
        existing = c.execute(
            "SELECT id FROM patients WHERE LOWER(name)=LOWER(?)",
            (patient_name,),
        ).fetchone()
        if not existing:
            c.execute(
                "INSERT INTO patients(name,category,months) VALUES(?,?,?)",
                (patient_name, category, months or 0),
            )

        c.execute(
            "INSERT INTO visits(patient,category,months,bp_sys,bp_dia,bp_status,action,next_visit,red_flag,visit_date,request_id)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (
                patient_name,
                category,
                months,
                bp_sys,
                bp_dia,
                bp_status,
                action_str,
                nxt,
                red,
                today().isoformat(),
                v.client_request_id,
            ),
        )
        c.commit()
    finally:
        c.close()
    return {"next_visit": nxt, "gap_days": gap, "red_flag": bool(red), "duplicate": False}


class PatientIn(BaseModel):
    name: str
    category: str = "pregnant"
    months: int = 0


@app.get("/api/patients")
def list_patients():
    c = db()
    patients = [dict(r) for r in c.execute("SELECT * FROM patients ORDER BY id DESC")]
    visits = [dict(r) for r in c.execute("SELECT * FROM visits ORDER BY id DESC")]
    c.close()
    latest = {}
    counts = {}
    for v in visits:
        p = v["patient"]
        counts[p] = counts.get(p, 0) + 1
        if p not in latest:
            latest[p] = v
    for p in patients:
        lv = latest.get(p["name"])
        p["visit_count"] = counts.get(p["name"], 0)
        p["last_visit"] = lv
        p["red_flag"] = bool(lv["red_flag"]) if lv else False
    return patients


@app.post("/api/patients")
def create_patient(p: PatientIn):
    name = p.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required")
    months = 0 if p.category == "newborn" else max(0, min(10, p.months))
    c = db()
    try:
        dup = c.execute("SELECT id FROM patients WHERE LOWER(name)=LOWER(?)", (name,)).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail=f"Patient '{name}' already exists")
        c.execute("INSERT INTO patients(name,category,months) VALUES(?,?,?)", (name, p.category, months))
        c.commit()
        pid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
    finally:
        c.close()
    return {"id": pid, "name": name, "category": p.category, "months": months}


@app.get("/api/visits")
def list_visits():
    c = db()
    rows = [dict(r) for r in c.execute("SELECT * FROM visits ORDER BY id DESC LIMIT 100")]
    c.close()
    return rows


@app.get("/api/summary")
def summary():
    tm = (today() + dt.timedelta(days=1)).isoformat()
    c = db()
    rows = c.execute(
        "SELECT patient, red_flag FROM visits v WHERE id=(SELECT MAX(id) FROM visits "
        "WHERE patient=v.patient) AND next_visit<=?",
        (tm,),
    ).fetchall()
    c.close()
    names, urgent = [r["patient"] for r in rows], [r["patient"] for r in rows if r["red_flag"]]
    return {
        "say": [
            f"நாளை {len(names)} வருகை, {len(urgent)} அவசரம்: " + ", ".join(names),
            f"Tomorrow {len(names)} visits, {len(urgent)} urgent: " + ", ".join(names),
        ],
        "names": names,
        "urgent": urgent,
    }


class AiParseIn(BaseModel):
    transcript: str
    history: list = []
    asr_confidence: float | None = None


@app.get("/api/ai_mode")
def ai_mode():
    """Let the frontend know whether AI mode is available (key is set)."""
    enabled = bool(os.getenv("OPENAI_API_KEY", "").strip())
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    return {"enabled": enabled, "model": model}


@app.post("/api/ai_parse")
def api_ai_parse(body: AiParseIn):
    """
    AI-powered parser using the structured system prompt.
    Passes the full conversation history so the LLM can resolve
    unclear / missing fields turn by turn.
    """
    c = db()
    patients = [dict(r) for r in c.execute("SELECT * FROM patients")]
    c.close()
    return ai_parse(body.transcript, body.history, patients, body.asr_confidence)


app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static"), html=True))

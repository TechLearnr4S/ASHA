"""ASHA Voice Register: speak a home visit, get a confirmed structured record.
Rule-based Tamil/Tanglish/English extractor + optional LLM AI parser."""
import datetime as dt
import difflib
import os
import re
import sqlite3
import tempfile
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from ai_parse import ai_parse

DB = os.getenv("DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "asha.db"))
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
            [
                ("Lakshmi K", "pregnant", 7),
                ("Lakshmi S", "pregnant", 4),
                ("Meena", "newborn", 0),
                ("Murugan", "tb", 2),
            ],
        )
        t = (today() + dt.timedelta(days=1)).isoformat()
        c.executemany(
            "INSERT INTO visits(patient,category,months,bp_sys,bp_dia,bp_status,action,next_visit,red_flag)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            [
                ("Meena", "newborn", 0, None, None, "normal", "", t, 0),
                ("Lakshmi S", "pregnant", 4, 150, 100, "high", "", t, 1),
                ("Murugan", "tb", 2, None, None, None, "missed", t, 1),
            ],
        )
    for col_sql in (
        "ALTER TABLE visits ADD COLUMN visit_date TEXT",
        "ALTER TABLE visits ADD COLUMN request_id TEXT",
        # Bug 4: track when months was last confirmed so we can estimate current month
        "ALTER TABLE patients ADD COLUMN months_updated_on TEXT",
    ):
        try:
            c.execute(col_sql)
        except sqlite3.OperationalError:
            pass
    c.execute("UPDATE visits SET visit_date=? WHERE visit_date IS NULL", (today().isoformat(),))
    # Bug 4: backfill missing months_updated_on with today (conservative – don't advance months we've never confirmed)
    c.execute("UPDATE patients SET months_updated_on=? WHERE months_updated_on IS NULL", (today().isoformat(),))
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
    # Hinglish & Hindi Devanagari numbers
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "che": 6, "saat": 7, "sat": 7, "aath": 8, "ath": 8,
    "nau": 9, "das": 10, "gyarah": 11, "barah": 12,
    "शून्य": 0, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5,
    "छह": 6, "छे": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    # Kanglish & Kannada numbers
    "ondu": 1, "eradu": 2, "mooru": 3, "muru": 3, "naalku": 4, "nalku": 4,
    "aidu": 5, "aelu": 7, "entu": 8, "ombattu": 9, "ombathu": 9,
    "hattu": 10, "hathu": 10, "hannondu": 11, "hanneradu": 12,
    "ಸೊನ್ನೆ": 0, "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5,
    "ಆರು": 6, "ಏಳು": 7, "ಎಂಟು": 8, "ಒಂಬತ್ತು": 9, "ಹತ್ತು": 10,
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
    ("முருகன்", "murugan"),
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

# Exact Hindi Devanagari script -> normalized English/Hinglish equivalents
HI_PHRASES = [
    ("लक्ष्मी", "lakshmi"),
    ("मीना", "meena"),
    ("प्रिया", "priya"),
    ("कविता", "kavitha"),
    ("मुरुगन", "murugan"),
    ("नवजात शिशु", "newborn"),
    ("नवजात", "newborn"),
    ("शिशु", "newborn"),
    ("बच्चा", "newborn"),
    ("बच्ची", "newborn"),
    ("बेबी", "newborn"),
    ("गर्भवती", "pregnant"),
    ("गर्भावस्था", "pregnant"),
    ("प्रेग्नेंट", "pregnant"),
    ("महीने", "months"),
    ("महीना", "months"),
    ("माह", "months"),
    ("मंथ्स", "months"),
    ("मंथ", "months"),
    ("रक्तचाप", "bp"),
    ("ब्लड प्रेशर", "bp"),
    ("बी.पी", "bp"),
    ("बीपी", "bp"),
    ("ओवर", "over"),
    ("बाय", "by"),
    ("बटा", "by"),
    ("बटे", "by"),
    ("सामान्य", "normal"),
    ("नॉर्मल", "normal"),
    ("ठीक", "normal"),
    ("उच्च", "high"),
    ("हाई", "high"),
    ("ज्यादा", "high"),
    ("अधिक", "high"),
    ("आयरन की गोली", "iron tablet"),
    ("आयरन", "iron"),
    ("फोलिक", "folic"),
    ("गोलियां", "tablets"),
    ("गोली", "tablet"),
    ("टेबलेट", "tablet"),
    ("टी.टी", "tt"),
    ("टीटी", "tt"),
    ("इंजेक्शन", "injection"),
    ("टीका", "injection"),
    ("सुई", "injection"),
    ("रेफरल", "referred"),
    ("रेफर", "referred"),
    ("भेजा", "referred"),
    ("नाम", "name"),
    ("जी हाँ", "yes"),
    ("हाँ", "yes"),
    ("हां", "yes"),
    ("जी", "yes"),
    ("सही", "yes"),
    ("नहीं", "no"),
    ("नही", "no"),
]

# Exact Kannada script -> normalized English/Kanglish equivalents
KN_PHRASES = [
    ("ಲಕ್ಷ್ಮಿ", "lakshmi"),
    ("ಮೀನಾ", "meena"),
    ("ಪ್ರಿಯಾ", "priya"),
    ("ಕವಿತಾ", "kavitha"),
    ("ಮುರುಗನ್", "murugan"),
    ("ನವಜಾತ ಶಿಶು", "newborn"),
    ("ಶಿಶು", "newborn"),
    ("ಮಗು", "newborn"),
    ("ಬೇಬಿ", "newborn"),
    ("ಗರ್ಭಿಣಿ", "pregnant"),
    ("ಗರ್ಭ", "pregnant"),
    ("ಪ್ರೆಗ್ನೆಂಟ್", "pregnant"),
    ("ತಿಂಗಳುಗಳು", "months"),
    ("ತಿಂಗಳು", "months"),
    ("ಮಂತ್ಸ್", "months"),
    ("ಮಂತ್", "months"),
    ("ರಕ್ತದೊತ್ತಡ", "bp"),
    ("ಬಿ.ಪಿ", "bp"),
    ("ಬಿಪಿ", "bp"),
    ("ಓವರ್", "over"),
    ("ಬೈ", "by"),
    ("ಸಾಮಾನ್ಯ", "normal"),
    ("ನಾರ್ಮಲ್", "normal"),
    ("ಸರಿಯಾಗಿದೆ", "normal"),
    ("ಹೆಚ್ಚು", "high"),
    ("ಹೈ", "high"),
    ("ಜಾಸ್ತಿ", "high"),
    ("ಕಬ್ಬಿಣದ ಮಾತ್ರೆ", "iron tablet"),
    ("ಐರನ್", "iron"),
    ("ಕಬ್ಬಿಣ", "iron"),
    ("ಫೋಲಿಕ್", "folic"),
    ("ಮಾತ್ರೆಗಳು", "tablets"),
    ("ಮಾತ್ರೆ", "tablet"),
    ("ಟ್ಯಾಬ್ಲೆಟ್", "tablet"),
    ("ಟಿ.ಟಿ", "tt"),
    ("ಟಿಟಿ", "tt"),
    ("ಇಂಜೆಕ್ಷನ್", "injection"),
    ("ಚುಚ್ಚುಮದ್ದು", "injection"),
    ("ರೆಫರ್", "referred"),
    ("ಕಳುಹಿಸಲಾಗಿದೆ", "referred"),
    ("ಹೆಸರು", "name"),
    ("ಹೌದು", "yes"),
    ("ಹೂಂ", "yes"),
    ("ಸರಿ", "yes"),
    ("ಇಲ್ಲ", "no"),
    ("ಬೇಡ", "no"),
]

# Bug 1: single source-of-truth for all month-word spellings so MONTH_W and the
# normalize_text regex can never drift apart.
MONTH_VARIANTS = [
    "madham", "maadham", "masam",
    "maasam", "masaam", "madam", "maatham", "matham", "maasa",
    "mahina", "mahine", "maheena", "maheene", "maah",
    "tingalu", "thingalu", "tinglu", "thinglu",
]
MONTH_W = set(MONTH_VARIANTS) | {"month", "months", "மாதம்", "மாதங்கள்", "महीना", "महीने", "माह", "ತಿಂಗಳು", "ತಿಂಗಳುಗಳು"}
ACTS = [
    ("iron", ("iron", "folic", "ஐரன்", "இரும்பு", "आयरन", "ಕಬ್ಬಿಣ", "ಐರನ್"), "iron tablets", "இரும்புச் சத்து மாத்திரை"),
    ("tt", ("tt", "tetanus", "injection", "ஊசி", "टीका", "सुई", "ಚುಚ್ಚುಮದ್ದು"), "TT injection", "TT ஊசி"),
    ("referred", ("refer", "referred", "referral", "பரிந்துரை", "रेफर", "ರೆಫರ್"), "referral", "பரிந்துரை"),
]

TB_TAKEN = ("taken", "took", "eduthaar", "eduthaan", "eduthaanga", "saappitaar", "எடுத்தார்", "சாப்பிட்டார்", "liya", "li", "khaya", "kha liya", "दवा ली", "दवाई ली", "लिया", "खाया", "tegondaru", "tegondide", "tindaru", "ತೆಗೆದುಕೊಂಡರು", "ಮಾತ್ರೆ ತೆಗೆದುಕೊಂಡರು")
TB_MISSED = ("missed", "skipped", "edukkala", "edukkavillai", "saappidala", "எடுக்கவில்லை", "nahi liya", "nahi li", "chhoot", "chhod", "छूट", "नहीं लिया", "नहीं ली", "tegondilla", "bittaru", "ತೆಗೆದುಕೊಳ್ಳಲಿಲ್ಲ", "ತೆಗೆದುಕೊಂಡಿಲ್ಲ")
TB_SYMPTOMS = [
    ("cough", ("cough", "irumal", "இருமல்", "khansi", "khaansi", "खांसी", "खाँसी", "kemmu", "ಕೆಮ್ಮು")),
    ("fever", ("fever", "kaaichal", "காய்ச்சல்", "bukhar", "bukhaar", "बुखार", "jvara", "jwara", "ಜ್ವರ")),
    ("weight_loss", ("weight loss", "edai kuraivu", "எடை குறைவு", "wazan kam", "वजन कम", "tuka kadime", "ತೂಕ ಕಡಿಮೆ")),
    ("blood_sputum", ("blood", "ratham", "இரத்தம்", "khoon", "खून", "raktha", "rakta", "ರಕ್ತ")),
    ("side_effects", ("side effect", "vomit", "vaanthi", "வாந்தி", "ulti", "उल्टी", "ವಾಂತಿ")),
]

YES_WORDS = {"yes", "yeah", "yep", "yup", "ok", "okay", "correct", "aama", "ama", "aamam", "aamaam", "seri", "sari", "haan", "han", "ji", "theek", "thik", "haudu", "houdu"}
NO_WORDS = {"no", "nope", "illa", "illai", "vendam", "nahi", "nahin", "mat", "beda"}

NAME_STOPWORDS = {
    "register", "add", "create", "new", "patient", "patients", "named", "called", "name",
    "peyar", "naam", "hesaru", "a", "an", "the", "is", "are", "was", "were", "am", "she", "he", "her", "his",
    "they", "it", "this", "that", "for", "of", "to", "in", "at", "with", "and", "or", "hai", "hain", "ko", "ka", "ki", "ke", "se", "mein",
    "pregnant", "pregnancy", "garbham", "karppam", "garbhvati", "garbh", "garbhini", "newborn", "baby", "kulandhai", "kuzhandhai", "shishu", "navjat", "baccha", "bacha", "magu",
    "month", "months", "madham", "maadham", "masam", "maasam", "masaam", "madam", "maatham", "matham", "maasa",
    "mahina", "mahine", "maheena", "maheene", "maah", "tingalu", "thingalu", "tinglu", "thinglu",
    "bp", "blood", "pressure", "over", "by", "bata", "bate",
    "bai", "on", "kku", "normal", "sariyaa", "high", "adhigam", "jyada", "jaasti", "low", "iron", "tablet",
    "tablets", "folic", "goli", "dawa", "davai", "maatre", "tt", "tetanus", "injection", "teeka", "suyi", "chuchumaddu", "refer", "referred", "referral",
    "takes", "taking", "take", "has", "have", "had", "received", "receive", "got", "given",
    "give", "kuduthen", "potachu", "saapdu", "liya", "diya", "khati", "lagwaya", "kottide", "tegondide",
    "yes", "yeah", "yep", "yup", "ok", "okay", "correct", "aama", "ama", "aamam", "aamaam", "seri", "sari", "haan", "han", "ji", "theek", "thik", "haudu", "houdu",
    "no", "nope", "illa", "illai", "vendam", "nahi", "nahin", "mat", "naya", "nayi", "beda", "hosa",
    "please", "record", "visit", "check", "today", "status",
}


def normalize_text(text: str) -> str:
    t = text.lower()
    # Replace Tamil/Hindi/Kannada/English attached separators safely around digits
    t = re.sub(r"(\d)\s*(?:க்கு|பை|ஓவர்|बाय|बटा|बटे|ओवर|ಬೈ|ಓವರ್|/|over|by|bai|bata|bate)\s*(\d)", r"\1 / \2", t)
    # Bug 1: split digit-attached month words using the single MONTH_VARIANTS list
    _mo_pat = "|".join(re.escape(v) for v in MONTH_VARIANTS)
    t = re.sub(rf"(\d+)(மாதம்|மாதங்கள்|மாசம்|महीना|महीने|माह|ತಿಂಗಳು|ತಿಂಗಳುಗಳು|months?|{_mo_pat})\b", r"\1 \2", t)
    t = re.sub(r"[,.!?;:\"()]+", " ", t)
    for k, v in TA_PHRASES + HI_PHRASES + KN_PHRASES:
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


# Bug 3: best-effort word-to-number conversion for BP context only.
# Tamil ASR usually returns digits; this handles English and common Tanglish variants.
# NEVER apply this in month-token context.
_EN_ONES = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
}
_TA_NUMS = {
    "nooru": 100, "nuru": 100,
    "irubadhu": 20, "irubathu": 20, "iruppadhu": 20,
    "muppadhu": 30, "muppadu": 30,
    "naarpadhu": 40, "naarpadu": 40,
    "aimbadhu": 50, "aimpadu": 50,
    "arubadhu": 60, "arupadu": 60,
    "ezhubadhu": 70, "ezhupadu": 70,
    "enbadhu": 80, "enbadu": 80,
    "thonnooru": 90, "thonnuru": 90,
    # Hinglish BP number words
    "sau": 100,
    "bees": 20, "bis": 20,
    "tees": 30, "tis": 30,
    "chalis": 40, "chaalis": 40,
    "pachas": 50, "pachaas": 50,
    "saath": 60, "sath": 60,
    "sattar": 70,
    "assi": 80,
    "nabbe": 90,
    # Kanglish BP number words
    "ippathu": 20, "ippattu": 20,
    "muvattu": 30, "moovattu": 30,
    "nalavattu": 40, "nalvattu": 40,
    "aivattu": 50,
    "aravattu": 60,
    "eppattu": 70,
    "embattu": 80, "embathu": 80,
    "tombattu": 90, "thombattu": 90,
}


def _words_to_bp_number(tokens: list[str], start: int) -> tuple[int | None, int]:
    """
    Try to read a BP number (systolic or diastolic) starting at `start` in `tokens`.
    Returns (value, tokens_consumed). Returns (None, 0) if nothing matched.
    Applied only in BP parsing context.
    """
    i = start
    n = len(tokens)
    total = 0

    if i < n and tokens[i] == "a":
        i += 1

    if i < n and tokens[i] in ("hundred", "nooru", "nuru"):
        total = 100
        i += 1
        if i < n and tokens[i] == "and":
            i += 1
        if i < n and tokens[i] in _EN_ONES:
            v2 = _EN_ONES[tokens[i]]
            total += v2
            i += 1
            if v2 >= 20 and v2 % 10 == 0 and i < n and tokens[i] in _EN_ONES and 1 <= _EN_ONES[tokens[i]] <= 9:
                total += _EN_ONES[tokens[i]]
                i += 1
        elif i < n and tokens[i] in _TA_NUMS:
            total += _TA_NUMS[tokens[i]]
            i += 1
    elif i < n and tokens[i] in _EN_ONES:
        v = _EN_ONES[tokens[i]]
        i += 1
        if i < n and tokens[i] == "hundred":
            total = v * 100
            i += 1
            if i < n and tokens[i] == "and":
                i += 1
            if i < n and tokens[i] in _EN_ONES:
                v2 = _EN_ONES[tokens[i]]
                total += v2
                i += 1
                if v2 >= 20 and v2 % 10 == 0 and i < n and tokens[i] in _EN_ONES and 1 <= _EN_ONES[tokens[i]] <= 9:
                    total += _EN_ONES[tokens[i]]
                    i += 1
        elif 1 <= v <= 2 and i < n and tokens[i] in _EN_ONES and _EN_ONES[tokens[i]] >= 10:
            # "one twenty" => 120, "one fifty five" => 155
            v2 = _EN_ONES[tokens[i]]
            total = v * 100 + v2
            i += 1
            if v2 >= 20 and v2 % 10 == 0 and i < n and tokens[i] in _EN_ONES and 1 <= _EN_ONES[tokens[i]] <= 9:
                total += _EN_ONES[tokens[i]]
                i += 1
        else:
            total = v
            if v >= 20 and v % 10 == 0 and i < n and tokens[i] in _EN_ONES and 1 <= _EN_ONES[tokens[i]] <= 9:
                total += _EN_ONES[tokens[i]]
                i += 1
    elif i < n and tokens[i] in _TA_NUMS:
        total = _TA_NUMS[tokens[i]]
        i += 1
        if total == 100 and i < n and tokens[i] in _TA_NUMS:
            total += _TA_NUMS[tokens[i]]
            i += 1
    elif i < n and tokens[i] in ("ek", "do", "ondu", "eradu") and i + 1 < n and tokens[i + 1] in ("sau", "nooru", "nuru"):
        # Hinglish/Kanglish: "ek sau bees" (120), "ondu nooru ippathu" (120)
        total = 100 if tokens[i] in ("ek", "ondu") else 200
        i += 2
        if i < n and tokens[i] in _TA_NUMS:
            total += _TA_NUMS[tokens[i]]
            i += 1

    consumed = i - start
    if consumed == 0 or total == 0:
        return None, 0
    return total, consumed


def _convert_bp_words_to_digits(raw: str) -> str:
    """
    Within `raw`, find word-form BP sequences adjacent to a separator (by/over/bai//)
    or immediately following the token 'bp', and replace them with digit strings.
    Returns the modified string; falls back to `raw` on any error.
    """
    tokens = raw.split()
    out = []
    i = 0
    _BP_SEPS = ("by", "over", "bai", "bata", "bate", "/")
    while i < len(tokens):
        t = tokens[i]
        # Detect separator
        if t in _BP_SEPS:
            # Try to convert the tokens before and after the separator
            # Look back: were the preceding tokens word-form numbers?
            # We'll handle this in the forward scan below; here just emit
            out.append(t)
            i += 1
        elif t == "bp":
            out.append(t)
            i += 1
            # Try to read two word-BP numbers separated by a separator
            val1, c1 = _words_to_bp_number(tokens, i)
            if val1 is not None:
                j = i + c1
                if j < len(tokens) and tokens[j] in _BP_SEPS:
                    val2, c2 = _words_to_bp_number(tokens, j + 1)
                    if val2 is not None:
                        out.append(str(val1))
                        out.append(tokens[j])
                        out.append(str(val2))
                        i = j + 1 + c2
                        continue
                # single number after bp (might be partial)
                out.append(str(val1))
                i = i + c1
        else:
            # Try forward: word-number SEP word-number
            val1, c1 = _words_to_bp_number(tokens, i)
            if val1 is not None:
                j = i + c1
                if j < len(tokens) and tokens[j] in _BP_SEPS:
                    val2, c2 = _words_to_bp_number(tokens, j + 1)
                    if val2 is not None:
                        out.append(str(val1))
                        out.append(tokens[j])
                        out.append(str(val2))
                        i = j + 1 + c2
                        continue
            out.append(t)
            i += 1
    return " ".join(out)


def readback(r: dict) -> list[str]:
    if r.get("category") == "tb":
        tokens = [a.strip() for a in (r.get("action") or "").split(",") if a.strip()]
        dose_en = "medicine taken" if "taken" in tokens else ("medicine missed" if "missed" in tokens else "")
        dose_ta = "மருந்து எடுத்தார்" if "taken" in tokens else ("மருந்து எடுக்கவில்லை" if "missed" in tokens else "")
        syms = [t for t in tokens if t not in ("taken", "missed")]
        parts_en = [p for p in [dose_en, *syms] if p]
        parts_ta = [p for p in [dose_ta, *syms] if p]
        en = f"{r['patient']}, TB treatment" + ("".join(", " + p for p in parts_en)) + ". Correct?"
        ta = f"{r['patient']}, TB சிகிச்சை" + ("".join(", " + p for p in parts_ta)) + ". சரியா?"
        return [ta, en]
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
    if field == "dose":
        return ["மருந்து எடுத்தாரா?", "Did the patient take the medicine?"]
    return ["தயவுசெய்து விவரங்களைச் சொல்லுங்கள்", "Please share the visit details."]


# Bug 4: estimated months helper (pregnant patients only)
def estimated_months(row) -> int | None:
    """Return current estimated pregnancy month, capped at 10. None for non-pregnant."""
    if row["category"] != "pregnant":
        return None
    months = row["months"] or 0
    updated = row["months_updated_on"] if "months_updated_on" in row.keys() else None
    if not updated:
        return months
    try:
        days_elapsed = (today() - dt.date.fromisoformat(updated)).days
    except (ValueError, TypeError):
        return months
    return min(10, months + days_elapsed // 30)


# Bug 5: smart short name for summaries — first name alone if unique, else first name + initial
def short_name(patient_name: str, all_patients) -> str:
    first = patient_name.split()[0]
    duplicates = sum(1 for p in all_patients if p["name"].split()[0] == first)
    if duplicates <= 1:
        return first
    parts = patient_name.split()
    return first + (" " + parts[1][0].upper() if len(parts) > 1 else "")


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
    new_words = {"new", "puthusu", "pudusu", "pudhusu", "naya", "nayi", "hosa"}
    explicit_new = (pending_field == "patient" or bool(base.get("patient_suggestion"))) and (
        has_no or any(w in new_words for w in t)
    )
    search_tokens = [w for w in t if w not in NAME_STOPWORDS and not w.isdigit()]
    if not explicit_new:
        for p in patients:
            first = p["name"].split()[0].lower()
            s = max([difflib.SequenceMatcher(None, first, w).ratio() for w in search_tokens] or [0])
            if s >= 0.75:
                scored.append((s, p))

    patient_suggestion = None  # Bug 2: filled when fuzzy-only match (< 1.0) for a single candidate
    if scored:
        top = max(s for s, _ in scored)
        cands = [p for s, p in scored if s >= top - 0.05]
        if len(cands) > 1:
            cands = (
                [p for p in cands if p["name"].split()[-1].lower() in t]
                or [
                    p for p in cands
                    if mo is not None and (estimated_months(p) if p["category"] == "pregnant" else p["months"]) == mo
                ]
                or cands
            )
        if len(cands) == 1:
            p = cands[0]
            first_norm = p["name"].split()[0].lower()
            # Bug 2: only auto-resolve on exact first-name match; fuzzy-only → ask worker
            is_exact = first_norm in search_tokens
            if is_exact:
                rec["patient"], rec["category"], conf["patient"] = p["name"], p["category"], round(top, 2)
                if rec["months"] is None or base.get("patient") != p["name"]:
                    rec["months"] = estimated_months(p) if p["category"] == "pregnant" else p["months"]
            else:
                # fuzzy match – do not silently merge; ask the worker
                heard_name = next(
                    (w for w in search_tokens if difflib.SequenceMatcher(None, first_norm, w).ratio() >= 0.75),
                    search_tokens[0] if search_tokens else text.strip(),
                )
                patient_suggestion = {
                    "heard": heard_name.capitalize(),
                    "candidates": [p["name"]],
                }
        else:
            amb = [p["name"] for p in cands]
    elif not rec["patient"]:
        # Bug 2 follow-up: resolve "aama"/"yes"/"seri" or candidate name against patient_suggestion in base
        base_suggestion = base.get("patient_suggestion")
        if base_suggestion and base_suggestion.get("candidates"):
            cand_name = base_suggestion["candidates"][0]
            cand_first = cand_name.split()[0].lower()
            # Check if worker confirmed the existing patient
            confirmed_existing = (
                has_yes
                or any(w == cand_first for w in t)
                or any(w == cand_name.lower() for w in t)
            )
            # Check if worker said "new" / "puthusu"
            confirmed_new = has_no or any(w in new_words for w in t)
            if confirmed_existing and not confirmed_new:
                # Resolve to existing patient
                c2 = db()
                existing_p = c2.execute(
                    "SELECT * FROM patients WHERE LOWER(name)=LOWER(?)", (cand_name,)
                ).fetchone()
                c2.close()
                if existing_p:
                    rec["patient"], rec["category"] = existing_p["name"], existing_p["category"]
                    if rec["months"] is None:
                        rec["months"] = (
                            estimated_months(existing_p) if existing_p["category"] == "pregnant" else existing_p["months"]
                        )
                    conf["patient"] = 1.0
            elif confirmed_new:
                # Treat as new patient with the originally heard name
                heard = base_suggestion.get("heard", "")
                if heard:
                    rec["patient"] = heard
                    conf["patient"] = 1.0
        if not rec["patient"]:
            # Bare surname letter ("K") answering disambiguation
            tail = [
                p for p in patients
                if len(p["name"].split()) > 1 and p["name"].split()[-1].lower() in t
            ]
            if len(tail) == 1:
                p0 = tail[0]
                rec["patient"], rec["category"] = p0["name"], p0["category"]
                rec["months"] = estimated_months(p0) if p0["category"] == "pregnant" else p0["months"]
                conf["patient"] = 1.0
            else:
                new_name = _extract_new_patient_name(raw, t, pending_field)
                if new_name:
                    rec["patient"] = new_name
                    conf["patient"] = 1.0

    # 3. Extract category and apply months
    if any(w in t for w in ("newborn", "baby", "kulandhai", "kuzhandhai", "shishu", "navjat", "baccha", "bacha", "magu")):
        rec["category"] = "newborn"
        if rec["months"] is None:
            rec["months"] = 0
    elif any(w in t for w in ("tb", "tuberculosis")):
        rec["category"] = "tb"
    elif any(w in t for w in ("pregnant", "pregnancy", "garbham", "karppam", "garbhvati", "garbh", "garbhini")) or (
        pending_field == "category" and "pregnant" in t
    ):
        rec["category"] = "pregnant"

    if mo is not None:
        rec["months"] = mo
        conf["months"] = 1.0
        if rec["category"] is None and mo >= 1:
            rec["category"] = "pregnant"

    # 4. Extract Blood Pressure (never invent missing number or accept out-of-range e.g. 120/480)
    # Bug 3: convert word-form BP numbers to digits ONLY in BP context, before the digit regex runs.
    # Tamil ASR usually returns digits; this is best-effort for English/Tanglish speech.
    bp_raw = _convert_bp_words_to_digits(raw)
    bp_match = re.search(r"\b(\d{2,3})\s*(?:/|by|bai|bata|bate|over|on|kku)\s*(\d{2,3})\b", bp_raw)
    if not bp_match and ("bp" in t or pending_field == "bp"):
        bp_match = re.search(r"\b(?:bp\s+)?(\d{2,3})\s+(\d{2,3})\b", bp_raw)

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
        incomplete_bp = re.search(r"\bbp\s+(\d{2,3})\b(?:\s*(?:/|by|bai|bata|bate|over|on|kku))?$", bp_raw) or re.search(
            r"\b(\d{2,3})\s+(?:over|by|bai|bata|bate)\s*$", bp_raw
        )
        if incomplete_bp:
            heard_bp = incomplete_bp.group(0)
            unclear.append({
                "field": "bp",
                "heard": heard_bp,
                "message_ta": f"BP {incomplete_bp.group(1)}... இரண்டாவது எண் என்ன?",
                "message_en": f"I heard {heard_bp}... what was the second BP number?",
            })
        elif any(w in t for w in ("normal", "sariyaa", "sariyana", "theek", "thik")):
            rec["bp_sys"] = rec["bp_dia"] = None
            rec["bp_status"] = "normal"
            conf["bp"] = 1.0
        elif any(w in t for w in ("high", "adhigam", "jyada", "jaasti")):
            rec["bp_sys"] = rec["bp_dia"] = None
            rec["bp_status"] = "high"
            conf["bp"] = 1.0

    # 5. Extract Iron tablets, TT injection, and Referral
    def _extract_care(field: str, kw_regex: str):
        filler = r"(?:taking|taken|received|receive|getting|given|had|got|any|she|he|her|his|is|has|for|ki)\s+"
        care_kws = r"iron|folic|tt|tetanus|injection|refer|referred|referral"
        if re.search(rf"\b(?:no|not|without|illa|illai|nahi|nahin|beda)\s+(?:{filler}){{0,2}}(?:{kw_regex})\b", raw) or re.search(
            rf"\b(?:{kw_regex})(?:\s+(?:tablet|tablets|injection|goli|teeka|maatre))?\s+(?:no(?!\s+(?:{care_kws})\b)|illa|illai|nahi|nahin|beda)\b",
            raw,
        ):
            rec[field] = False
        elif re.search(rf"\b(?:{kw_regex})\b", raw):
            rec[field] = True

    _extract_care("iron", r"iron|folic")
    _extract_care("tt", r"tt|tetanus|injection")
    _extract_care("referred", r"refer|referred|referral")

    # Contextual YES / NO (and direct verb/noun answers) when responding to a pending care question
    if pending_field in ("iron", "tt", "referred") and rec.get(pending_field) is None:
        neg_ctx = has_no or any(
            w in t for w in ("not", "never", "didnt", "didn't", "dont", "don't", "saapidala", "edukkala", "edukkavillai", "podala", "nahi", "nahin", "beda", "tegondilla", "kodilla")
        )
        pos_ctx = has_yes or (
            pending_field == "iron"
            and any(w in t for w in ("taking", "taken", "takes", "take", "given", "give", "got", "received", "tablet", "tablets", "kuduthen", "saapdu", "saapduranga", "saappitaar", "eduthaanga", "goli", "liya", "diya", "khati", "maatre", "tegondide", "kottide", "tintha"))
        ) or (
            pending_field == "tt"
            and any(w in t for w in ("received", "receive", "given", "taken", "got", "potachu", "pottachu", "pottaachu", "lagwaya", "lagaya", "laga", "teeka", "liya", "diya", "chuchumaddu", "haakiside", "hakside", "tegondide"))
        )
        if neg_ctx:
            rec[pending_field] = False
        elif pos_ctx:
            rec[pending_field] = True

    _sync_actions(rec)

    # 5b. TB dose & symptom extraction (keep existing symptoms on correction)
    if rec.get("category") == "tb":
        raw_lower = text.lower()
        existing_tokens = [a.strip() for a in (rec.get("action") or "").split(",") if a.strip()]
        dose = next((tok for tok in existing_tokens if tok in ("taken", "missed")), None)
        syms = [tok for tok in existing_tokens if tok not in ("taken", "missed")]

        has_taken = any(kw in raw_lower for kw in TB_TAKEN)
        has_missed = any(kw in raw_lower for kw in TB_MISSED)
        if has_taken and has_missed:
            dose = "missed"
            conf["dose"] = 0.5
        elif has_missed:
            dose = "missed"
        elif has_taken:
            dose = "taken"
        elif pending_field == "dose":
            if has_no:
                dose = "missed"
            elif has_yes:
                dose = "taken"

        for sym_name, sym_kws in TB_SYMPTOMS:
            if any(kw in raw_lower for kw in sym_kws) and sym_name not in syms:
                syms.append(sym_name)

        tb_tokens = ([dose] if dose else []) + syms
        rec["action"] = ",".join(tb_tokens)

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
    if rec["category"] == "tb":
        tb_toks = [a.strip() for a in (rec.get("action") or "").split(",") if a.strip()]
        if "taken" not in tb_toks and "missed" not in tb_toks:
            missing.append("dose")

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
    elif patient_suggestion:
        # Bug 2: fuzzy-only match – do not auto-resolve, ask the worker
        conv_state = "awaiting_missing_field"
        next_field = "patient"
        heard = patient_suggestion["heard"]
        cand = patient_suggestion["candidates"][0]
        question = [
            f"'{heard}' என்று கேட்டது. இது {cand}-ஆ, இல்லை புதுசா?",
            f"I heard '{heard}'. Is this {cand}, or a new patient?",
        ]
        say = None
    elif unclear:
        conv_state = "awaiting_missing_field"
        next_field = unclear[0]["field"]
        question = [unclear[0]["message_ta"], unclear[0]["message_en"]]
    elif missing:
        conv_state = "awaiting_missing_field"
        next_field = missing[0]
        question = _question_for(next_field, rec)

    # Also treat patient_suggestion as "not ready to confirm"
    if patient_suggestion and conv_state == "awaiting_missing_field":
        say = None
    else:
        say = readback(rec) if (not missing and not amb and not unclear and not patient_suggestion) else None
    return {
        "record": rec,
        "confidence": conf,
        "missing": missing,
        "ambiguous": amb,
        "unclear": unclear,
        "patient_suggestion": patient_suggestion,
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

    # Simplified demo rules (NOT clinical guidance; verify against national TB programme guidance)
    if category == "tb":
        gap = 1
    else:
        gap = 7 if category == "newborn" else (14 if (months or 0) >= 7 else 30)
    nxt = (today() + dt.timedelta(days=gap)).isoformat()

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
                    "missed_streak": 0,
                    "referral_advised": bool(dup["red_flag"]),
                    "duplicate": True,
                }

        missed_streak = 0
        if category == "tb":
            if "missed" in acts:
                missed_streak = 1
                prev_rows = c.execute(
                    "SELECT action FROM visits WHERE LOWER(patient)=LOWER(?) ORDER BY id DESC",
                    (patient_name,),
                ).fetchall()
                for pr in prev_rows:
                    ptoks = [a.strip() for a in (pr["action"] or "").split(",") if a.strip()]
                    if "taken" in ptoks:
                        break
                    if "missed" in ptoks:
                        missed_streak += 1
                    else:
                        break
            red = int(missed_streak >= 2 or "blood_sputum" in acts or "side_effects" in acts)
        else:
            red = int((bp_sys or 0) >= 140 or (bp_dia or 0) >= 90 or bp_status == "high")

        # Auto-register new patient if not already present (case-insensitive)
        existing = c.execute(
            "SELECT id FROM patients WHERE LOWER(name)=LOWER(?)",
            (patient_name,),
        ).fetchone()
        if not existing:
            # Bug 4: record months_updated_on so estimated_months can advance over time
            c.execute(
                "INSERT INTO patients(name,category,months,months_updated_on) VALUES(?,?,?,?)",
                (patient_name, category, months or 0, today().isoformat()),
            )
        elif category == "pregnant" and months is not None:
            # Bug 4: update confirmed months and the date they were confirmed
            c.execute(
                "UPDATE patients SET months=?, months_updated_on=? WHERE LOWER(name)=LOWER(?)",
                (months, today().isoformat(), patient_name),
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
    return {
        "next_visit": nxt,
        "gap_days": gap,
        "red_flag": bool(red),
        "missed_streak": missed_streak,
        "referral_advised": bool(red),
        "duplicate": False,
    }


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
        # Bug 4: expose the time-advanced estimated months for pregnant patients
        p["estimated_months"] = estimated_months(p)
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
        "SELECT patient, category, red_flag FROM visits v WHERE id=(SELECT MAX(id) FROM visits "
        "WHERE patient=v.patient) AND (next_visit<=? OR category='tb')",
        (tm,),
    ).fetchall()
    all_patients = c.execute("SELECT name FROM patients").fetchall()
    c.close()
    # Bug 5: use short_name so two Lakshmis are disambiguated; never print "TB" next to a name
    names = [
        f"{short_name(r['patient'], all_patients)}: dose check" if r["category"] == "tb"
        else r["patient"]
        for r in rows
    ]
    urgent = [short_name(r["patient"], all_patients) for r in rows if r["red_flag"]]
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

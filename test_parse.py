"""Run: python test_parse.py  (checks extractor, conversation flow, DB ops, and safety rules)"""
import os

os.environ["DB_PATH"] = "/tmp/asha_test.db"
if os.path.exists("/tmp/asha_test.db"):
    os.remove("/tmp/asha_test.db")

from fastapi import HTTPException
import ai_parse
from main import (
    ParseIn,
    PatientIn,
    VisitIn,
    api_parse,
    create_patient,
    health,
    list_patients,
    list_visits,
    parse,
    save_visit,
    summary,
)


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    assert cond, name


# 1. Tanglish sentence resolves to the right Lakshmi using the months spoken
r = parse("Lakshmi, ezhu madham, BP normal, iron tablet kuduthen")
check("1. tanglish: Lakshmi + 7 months -> Lakshmi K", r["record"]["patient"] == "Lakshmi K")
check("2. tanglish: BP normal captured", r["record"]["bp_status"] == "normal")
check("3. tanglish: iron tablet action", r["record"]["action"] == "iron" and r["record"]["iron"] is True)
check("4. read-back is produced in Tamil and English", r["say"] and len(r["say"]) == 2)

# 2. Tamil script name, English words in Tamil script, and number words
r = parse("லக்ஷ்மி ஏழு மாதம் பிபி 150 பை 100")
check("5. tamil script: name + months + BP", r["record"]["patient"] == "Lakshmi K" and r["record"]["bp_sys"] == 150 and r["record"]["bp_dia"] == 100)

r_ta = parse("பிரியா கர்ப்பிணி ஏழு மாதம் பிபி 120 ஓவர் 80 அயர்ன் டேப்லெட் டிடி ஊசி")
check(
    "6. tamil script transliterated English words parsed",
    r_ta["record"]["patient"] == "Priya"
    and r_ta["record"]["category"] == "pregnant"
    and r_ta["record"]["months"] == 7
    and r_ta["record"]["bp_sys"] == 120
    and r_ta["record"]["bp_dia"] == 80
    and r_ta["record"]["bp_status"] == "normal"
    and r_ta["record"]["iron"] is True
    and r_ta["record"]["tt"] is True,
)

# 3. Ambiguity: two Lakshmis and nothing to split them -> app must ask, not guess
r = parse("Lakshmi BP 120/80")
check("7. ambiguous name returns both candidates", sorted(r["ambiguous"]) == ["Lakshmi K", "Lakshmi S"])
check("8. ambiguous name produces no read-back yet", r["say"] is None)
r = parse("K", base=r["record"])
check("9. answering 'K' resolves the name", r["record"]["patient"] == "Lakshmi K")

# 4. Blood pressure extraction variants & validation
for phrase in ("120 over 80", "BP 120 over 80", "120 by 80", "120/80", "BP 120 80"):
    bp_r = parse(phrase)
    check(
        f"10. BP variant '{phrase}' -> 120/80 normal",
        bp_r["record"]["bp_sys"] == 120
        and bp_r["record"]["bp_dia"] == 80
        and bp_r["record"]["bp_status"] == "normal",
    )

bad_bp = parse("Priya 7 months pregnant BP 120/480")
check(
    "11. invalid BP 120/480 is rejected and marked unclear",
    bad_bp["record"]["bp_sys"] is None and len(bad_bp["unclear"]) == 1 and bad_bp["unclear"][0]["field"] == "bp",
)

half_bp = parse("Priya 7 months pregnant BP 150 by")
check(
    "12. incomplete BP '150 by' is marked unclear without guessing",
    half_bp["record"]["bp_dia"] is None and len(half_bp["unclear"]) == 1 and half_bp["unclear"][0]["field"] == "bp",
)

# 5. Missing fields and preserving existing values
r = parse("Lakshmi S, nalu madham")
check("13. missing BP is reported for a pregnant patient", r["missing"] == ["bp"])

r_new = parse("Register a pregnant patient named Kavitha")
check(
    "14. new patient + category extracted, asks for months next",
    r_new["record"]["patient"] == "Kavitha"
    and r_new["record"]["category"] == "pregnant"
    and r_new["next_field"] == "months",
)
r_new2 = parse("7", base=r_new["record"], guided=True, pending_field="months")
check(
    "15. contextual months answer preserves patient and category",
    r_new2["record"]["patient"] == "Kavitha"
    and r_new2["record"]["category"] == "pregnant"
    and r_new2["record"]["months"] == 7
    and r_new2["next_field"] == "bp",
)

# 6. Correction only changes the field spoken & supports Iron / TT / Referral negatives
base = parse("Lakshmi K ezhu madham BP normal iron tablet")["record"]
r = parse("illa BP 150 by 100", base=base)
check("16. correction updates BP only and preserves iron", r["record"]["bp_sys"] == 150 and r["record"]["bp_status"] == "high" and r["record"]["action"] == "iron")

r_care = parse("Priya 7 months pregnant BP 120/80 iron tablet no tt referred")
check(
    "17. iron=True, tt=False, referred=True extracted accurately",
    r_care["record"]["iron"] is True and r_care["record"]["tt"] is False and r_care["record"]["referred"] is True and r_care["record"]["action"] == "iron,referred",
)

# 7. Section 14 Final Acceptance Test (multi-turn guided conversation -> save once)
t1 = api_parse(ParseIn(transcript="Register a new pregnant patient named Priya. She is 7 months pregnant.", guided=True))
check(
    "18a. acceptance turn 1: Priya, pregnant, 7 months -> asks BP",
    t1["record"]["patient"] == "Priya"
    and t1["record"]["category"] == "pregnant"
    and t1["record"]["months"] == 7
    and t1["next_field"] == "bp",
)

t2 = api_parse(ParseIn(transcript="120 over 80.", base=t1["record"], guided=True, pending_field="bp"))
check(
    "18b. acceptance turn 2: 120/80 normal -> preserves Priya/7 -> asks iron",
    t2["record"]["patient"] == "Priya"
    and t2["record"]["months"] == 7
    and t2["record"]["bp_sys"] == 120
    and t2["record"]["bp_dia"] == 80
    and t2["record"]["bp_status"] == "normal"
    and t2["next_field"] == "iron",
)

t3 = api_parse(ParseIn(transcript="Yes, she takes iron tablets.", base=t2["record"], guided=True, pending_field="iron"))
check(
    "18c. acceptance turn 3: iron=True -> preserves all -> asks TT",
    t3["record"]["iron"] is True
    and t3["record"]["bp_sys"] == 120
    and t3["next_field"] == "tt",
)

t4 = api_parse(ParseIn(transcript="Yes, she has received her TT injection.", base=t3["record"], guided=True, pending_field="tt"))
check(
    "18d. acceptance turn 4: tt=True -> ready for confirmation with read-back",
    t4["record"]["tt"] is True
    and t4["record"]["action"] == "iron,tt"
    and t4["missing"] == []
    and t4["state"] == "awaiting_confirmation"
    and t4["say"] is not None,
)

# Save once with idempotency request_id
req_id = "acceptance-test-req-1"
v1 = save_visit(VisitIn(record=t4["record"], client_request_id=req_id))
v2 = save_visit(VisitIn(record=t4["record"], client_request_id=req_id))
check("18e. acceptance save: succeeds once and deduplicates retries", v1["duplicate"] is False and v2["duplicate"] is True and v1["red_flag"] is False)
priya_visits = [v for v in list_visits() if v["patient"] == "Priya"]
check("18f. acceptance DB check: Priya auto-registered and exactly 1 visit saved", len(priya_visits) == 1 and any(p["name"] == "Priya" for p in list_patients()))

# 8. Patient registration, duplicate prevention, and business rules
created = create_patient(PatientIn(name="Anitha M", category="pregnant", months=6))
check("19a. patient registration creates Anitha M", created["name"] == "Anitha M")
dup_blocked = False
try:
    create_patient(PatientIn(name="anitha m", category="pregnant", months=6))
except HTTPException as e:
    dup_blocked = e.status_code == 409
check("19b. duplicate patient registration blocked with 409", dup_blocked)

v = save_visit(VisitIn(record={"patient": "Lakshmi K", "category": "pregnant", "months": 7, "bp_sys": 150, "bp_dia": 100}))
check("20a. BP 150/100 raises the red flag and 14 day gap", v["red_flag"] is True and v["gap_days"] == 14)
v = save_visit(VisitIn(record={"patient": "Meena", "category": "newborn", "months": 0, "bp_status": "normal"}))
check("20b. newborn -> 7 day gap, no flag", v["gap_days"] == 7 and v["red_flag"] is False)

# 9. Health & summary APIs
check("21. /health and /api/summary work", health()["ok"] is True and len(summary()["say"]) == 2)

# 10. AI parser schema & fallback checks
os.environ.pop("OPENAI_API_KEY", None)
res_no_key = ai_parse.ai_parse("Lakshmi ezhu madham", [], [{"name": "Lakshmi K", "category": "pregnant", "months": 7}])
check("22. ai_parse returns graceful error when OPENAI_API_KEY is unset", res_no_key.get("error") == "no_api_key" and isinstance(res_no_key["record"]["action"], list))

norm = ai_parse._normalize_result('```json\n{"status":"confirm","record":{"patient":"Lakshmi K","action":"iron, tt"}}\n```')
check("23. ai_parse _normalize_result strips fences, fills defaults, and normalizes action list", norm["status"] == "confirm" and norm["record"]["action"] == ["iron", "tt"] and norm["unclear"] == [] and norm["record"]["bp_sys"] is None)

print("ALL TESTS PASSED")

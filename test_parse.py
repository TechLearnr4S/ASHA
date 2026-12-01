"""Run: python test_parse.py  (checks extractor, conversation flow, DB ops, and safety rules)"""
import os
import tempfile

_TEST_DB = os.path.join(tempfile.gettempdir(), "asha_test.db")
os.environ["DB_PATH"] = _TEST_DB
if os.path.exists(_TEST_DB):
    os.remove(_TEST_DB)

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

# 11. TB treatment follow-up tests
tb1 = parse("Murugan medicine eduthaar")
check("24. TB: 'Murugan medicine eduthaar' -> category tb, action contains taken", tb1["record"]["category"] == "tb" and "taken" in tb1["record"]["action"])

tb2 = parse("Murugan medicine edukkala")
check("25. TB: 'Murugan medicine edukkala' -> action contains missed", "missed" in tb2["record"]["action"])

tb3 = parse("Murugan cough, medicine eduthaan")
check("26. TB: 'Murugan cough, medicine eduthaan' -> action contains taken and cough", "taken" in tb3["record"]["action"] and "cough" in tb3["record"]["action"])

tb4 = parse("Murugan irumal ratham")
check("27. TB: 'Murugan irumal ratham' without dose -> missing==['dose'] and blood_sputum in action", tb4["missing"] == ["dose"] and "blood_sputum" in tb4["record"]["action"])

# Saving "missed" for Murugan (whose seeded latest visit is already "missed") -> missed_streak==2, red_flag True
tb_s1 = save_visit(VisitIn(record={"patient": "Murugan", "category": "tb", "months": 2, "action": "missed"}))
check("28. TB: consecutive missed -> missed_streak==2, red_flag=True, referral_advised=True", tb_s1["missed_streak"] == 2 and tb_s1["red_flag"] is True and tb_s1["referral_advised"] is True)

# Saving "taken" after misses -> streak resets to 0, red_flag False
tb_s2 = save_visit(VisitIn(record={"patient": "Murugan", "category": "tb", "months": 2, "action": "taken"}))
check("29. TB: taken after misses -> missed_streak==0, red_flag=False", tb_s2["missed_streak"] == 0 and tb_s2["red_flag"] is False)

# --- Regression tests for Bugs 1-5 ---
import datetime as dt
from main import db, estimated_months

# Bug 1: maasam & attached-number month variants
b1a = parse("Lakshmi ezhu maasam pregnant BP normal")
check(
    "30. Bug 1: 'Lakshmi ezhu maasam pregnant BP normal' -> Lakshmi K, 7, normal",
    b1a["record"]["patient"] == "Lakshmi K"
    and b1a["record"]["months"] == 7
    and b1a["record"]["bp_status"] == "normal",
)
b1b = parse("Kavitha 5maasam BP 120/80")
check("31. Bug 1: 'Kavitha 5maasam BP 120/80' -> months 5", b1b["record"]["months"] == 5)
b1c = parse("Lakshmi ezhu madham pregnant BP normal")
check(
    "32. Bug 1: 'Lakshmi ezhu madham' still works",
    b1c["record"]["patient"] == "Lakshmi K" and b1c["record"]["months"] == 7,
)

# Bug 2: fuzzy-only patient match must not silently merge
b2a = parse("Meenu newborn")
check(
    "33. Bug 2: 'Meenu newborn' -> patient is None and suggests Meena",
    b2a["record"]["patient"] is None
    and b2a["patient_suggestion"] is not None
    and b2a["patient_suggestion"]["candidates"] == ["Meena"]
    and b2a["state"] == "awaiting_missing_field"
    and b2a["next_field"] == "patient"
    and b2a["say"] is None,
)
b2b = parse("Meena newborn")
check(
    "34. Bug 2: exact 'Meena newborn' resolves with no suggestion",
    b2b["record"]["patient"] == "Meena" and b2b["patient_suggestion"] is None,
)
b2_base = {**b2a["record"], "patient_suggestion": b2a["patient_suggestion"]}
b2c = parse("aama", base=b2_base, pending_field="patient")
check("35. Bug 2: follow-up 'aama' resolves to Meena", b2c["record"]["patient"] == "Meena")
b2d = parse("Meena", base=b2_base, pending_field="patient")
check("36. Bug 2: follow-up 'Meena' resolves to Meena", b2d["record"]["patient"] == "Meena")
b2e = parse("new", base=b2_base, pending_field="patient")
check("37. Bug 2: follow-up 'new' resolves to new patient Meenu", b2e["record"]["patient"] == "Meenu")

# Bug 3: spoken BP words
b3a = parse("Lakshmi S nalu madham BP one twenty by eighty")
check(
    "38. Bug 3: 'BP one twenty by eighty' -> 120/80 normal",
    b3a["record"]["patient"] == "Lakshmi S"
    and b3a["record"]["bp_sys"] == 120
    and b3a["record"]["bp_dia"] == 80
    and b3a["record"]["bp_status"] == "normal",
)
b3b = parse("BP one fifty by one hundred")
check(
    "39. Bug 3: 'BP one fifty by one hundred' -> 150/100 high",
    b3b["record"]["bp_sys"] == 150
    and b3b["record"]["bp_dia"] == 100
    and b3b["record"]["bp_status"] == "high",
)
b3c = parse("nooru irubadhu by enbadhu")
check(
    "40. Bug 3: 'nooru irubadhu by enbadhu' -> 120/80",
    b3c["record"]["bp_sys"] == 120 and b3c["record"]["bp_dia"] == 80,
)
b3d = parse("BP eighty by one twenty")
check(
    "41. Bug 3: 'BP eighty by one twenty' rejected as invalid",
    b3d["record"]["bp_sys"] is None
    and len(b3d["unclear"]) == 1
    and b3d["unclear"][0]["field"] == "bp",
)
b3e = parse("ezhu madham")
check("42. Bug 3: 'ezhu madham' still gives 7 months", b3e["record"]["months"] == 7)

# Bug 4: pregnancy months advance over time
ago_65 = (dt.date.today() - dt.timedelta(days=65)).isoformat()
ago_300 = (dt.date.today() - dt.timedelta(days=300)).isoformat()
check(
    "43. Bug 4: months=4 updated 65 days ago -> estimated_months == 6",
    estimated_months({"category": "pregnant", "months": 4, "months_updated_on": ago_65}) == 6,
)
check(
    "44. Bug 4: estimated_months caps at 10",
    estimated_months({"category": "pregnant", "months": 4, "months_updated_on": ago_300}) == 10,
)
save_visit(VisitIn(record={"patient": "Lakshmi K", "category": "pregnant", "months": 7, "bp_status": "normal"}))
_c = db()
_row = _c.execute("SELECT months, months_updated_on FROM patients WHERE name='Lakshmi K'").fetchone()
_c.close()
check(
    "45. Bug 4: saving pregnant visit updates months and months_updated_on",
    _row["months"] == 7 and _row["months_updated_on"] == dt.date.today().isoformat(),
)

# Bug 5: summary disambiguates duplicate first names & keeps TB private
_sum = summary()
check(
    "46. Bug 5: summary urgent list uses 'Lakshmi S', not 'Lakshmi'",
    "Lakshmi S" in _sum["urgent"] and "Lakshmi" not in _sum["urgent"],
)
check(
    "47. Bug 5: TB patient does not have 'TB' in any summary name string",
    all("tb" not in n.lower() for n in _sum["names"]),
)

# Acceptance checklist sentences
acc1 = parse("Lakshmi, seven months pregnant, BP normal, iron tablets given")
check(
    "48. Acceptance: 'Lakshmi, seven months pregnant, BP normal, iron tablets given'",
    acc1["record"]["patient"] == "Lakshmi K"
    and acc1["record"]["months"] == 7
    and acc1["record"]["bp_status"] == "normal"
    and acc1["record"]["iron"] is True,
)
acc2 = parse("Priya ettu madham BP 160 by 110 referred")
acc2_save = save_visit(VisitIn(record=acc2["record"]))
check(
    "49. Acceptance: 'Priya ettu madham BP 160 by 110 referred' -> red_flag & referred",
    acc2["record"]["referred"] is True and acc2_save["red_flag"] is True,
)

# Contextual care answers when pending_field is iron / tt
_ir_base = parse("Lakshmi ezhu maasam pregnant BP normal", guided=True)["record"]
check(
    "50. Pending iron: 'taking' / 'tablet' / 'kuduthen' -> iron=True",
    parse("taking", base=_ir_base, guided=True, pending_field="iron")["record"]["iron"] is True
    and parse("tablet", base=_ir_base, guided=True, pending_field="iron")["record"]["iron"] is True
    and parse("kuduthen", base=_ir_base, guided=True, pending_field="iron")["record"]["iron"] is True,
)
check(
    "51. Pending iron: 'not taking' -> iron=False",
    parse("not taking", base=_ir_base, guided=True, pending_field="iron")["record"]["iron"] is False,
)

# Hindi (Devanagari) & Hinglish tests
hi1 = parse("लक्ष्मी सात महीने गर्भवती बीपी 150 बटा 100 आयरन की गोली")
check(
    "52. Hindi Devanagari: Lakshmi K, 7 months, BP 150/100 high, iron=True",
    hi1["record"]["patient"] == "Lakshmi K"
    and hi1["record"]["months"] == 7
    and hi1["record"]["bp_sys"] == 150
    and hi1["record"]["bp_dia"] == 100
    and hi1["record"]["bp_status"] == "high"
    and hi1["record"]["iron"] is True,
)
hi2 = parse("Lakshmi saat mahine garbhvati BP ek sau bees bata assi")
check(
    "53. Hinglish: Lakshmi K, 7 months, BP 120/80 normal",
    hi2["record"]["patient"] == "Lakshmi K"
    and hi2["record"]["months"] == 7
    and hi2["record"]["bp_sys"] == 120
    and hi2["record"]["bp_dia"] == 80
    and hi2["record"]["bp_status"] == "normal",
)
hi3 = parse("Kavitha 5mahine BP normal")
check("54. Hinglish attached month: '5mahine' -> months 5", hi3["record"]["months"] == 5 and hi3["record"]["bp_status"] == "normal")
check(
    "55. Hinglish pending iron: 'goli liya' -> True, 'nahi' -> False",
    parse("goli liya", base=_ir_base, guided=True, pending_field="iron")["record"]["iron"] is True
    and parse("nahi", base=_ir_base, guided=True, pending_field="iron")["record"]["iron"] is False,
)
hi4 = parse("मुरुगन खांसी दवा ली")
check(
    "56. Hindi TB: 'मुरुगन खांसी दवा ली' -> tb, taken, cough",
    hi4["record"]["category"] == "tb" and "taken" in hi4["record"]["action"] and "cough" in hi4["record"]["action"],
)

# Kannada & Kanglish tests
kn1 = parse("ಲಕ್ಷ್ಮಿ ಏಳು ತಿಂಗಳು ಗರ್ಭಿಣಿ ಬಿಪಿ 150 ಬೈ 100 ಕಬ್ಬಿಣದ ಮಾತ್ರೆ")
check(
    "57. Kannada: Lakshmi K, 7 months, BP 150/100 high, iron=True",
    kn1["record"]["patient"] == "Lakshmi K"
    and kn1["record"]["months"] == 7
    and kn1["record"]["bp_sys"] == 150
    and kn1["record"]["bp_dia"] == 100
    and kn1["record"]["bp_status"] == "high"
    and kn1["record"]["iron"] is True,
)
kn2 = parse("Lakshmi aelu tingalu garbhini BP ondu nooru ippathu by embattu")
check(
    "58. Kanglish: Lakshmi K, 7 months, BP 120/80 normal",
    kn2["record"]["patient"] == "Lakshmi K"
    and kn2["record"]["months"] == 7
    and kn2["record"]["bp_sys"] == 120
    and kn2["record"]["bp_dia"] == 80
    and kn2["record"]["bp_status"] == "normal",
)
kn3 = parse("Kavitha 5tingalu BP normal")
check("59. Kanglish attached month: '5tingalu' -> months 5", kn3["record"]["months"] == 5 and kn3["record"]["bp_status"] == "normal")
check(
    "60. Kanglish pending iron: 'maatre' -> True, 'beda' -> False",
    parse("maatre", base=_ir_base, guided=True, pending_field="iron")["record"]["iron"] is True
    and parse("beda", base=_ir_base, guided=True, pending_field="iron")["record"]["iron"] is False,
)
kn4 = parse("ಮುರುಗನ್ ಕೆಮ್ಮು ಮಾತ್ರೆ ತೆಗೆದುಕೊಂಡರು")
check(
    "61. Kannada TB: 'ಮುರುಗನ್ ಕೆಮ್ಮು ಮಾತ್ರೆ ತೆಗೆದುಕೊಂಡರು' -> tb, taken, cough",
    kn4["record"]["category"] == "tb" and "taken" in kn4["record"]["action"] and "cough" in kn4["record"]["action"],
)

print("ALL TESTS PASSED")

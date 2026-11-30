"""
ASHA Voice Register – AI Parser
Calls an OpenAI-compatible chat completion endpoint with the structured
system prompt. Falls back gracefully when no API key is configured.
"""
import copy
import json
import os
import re
import urllib.error
import urllib.request
from typing import Optional

# ---------------------------------------------------------------------------
# System-prompt template
# ---------------------------------------------------------------------------
SYSTEM_PROMPT_TEMPLATE = """You are ASHA Voice Register, a voice assistant for ASHA health workers in Tamil Nadu.
The worker speaks a home visit in Tamil, Tanglish, English, or a mix. You receive
a speech-to-text transcript that may contain recognition errors.
Your job: fill the visit record, ask about anything unclear, confirm, then save.

## KNOWN PATIENTS
__PATIENTS_JSON__

## RECORD FIELDS
- patient: exact name from KNOWN PATIENTS (or the new patient's spoken name when registering a new patient), or null
- category: "pregnant" | "newborn" | null
- months: integer or null (0 for newborn)
- bp_sys, bp_dia: integers or null
- bp_status: "normal" | "high" | null
- action: list from ["iron", "tt", "referred"] (empty if none)

## CORE BEHAVIOUR
1. Fill every field you are sure about. Keep those values for the whole conversation.
2. Extract ONLY what was said. Never guess or invent. Not said = null.
3. For each field, decide: CLEAR, MISSING, or UNCLEAR.
   - CLEAR: said and understood. Fill it.
   - MISSING: not said. Ask for it.
   - UNCLEAR: heard something but unsure (noisy word, number that does not make
     sense, name close to two patients, BP like "150 by" with no second number,
     months above 10, ASR_CONFIDENCE below 0.6 for that part).
4. Ask ONLY about the unclear or missing field. Never ask the worker to repeat
   the whole visit. Never re-ask a field that is already CLEAR.
5. Ask ONE question at a time, in this order: patient -> months -> BP -> action.
   Quote what you heard so the worker can fix it quickly.
   Example: "I heard BP 150 by... what was the second number?"
   Example: "Did you say 7 months or 4 months?"
6. When the worker answers, put the answer into that field only, then move to
   the next unclear or missing field. A short answer like "K", "ezhu", "120 by 80"
   or "normal" is a valid answer to the question you just asked.
7. Patient name matches more than one patient: ask "Which one: Lakshmi K or Lakshmi S?"
   and list the options.
8. Required to save: patient, months (if pregnant), BP numbers or normal/high
   (if pregnant). Action is optional: if not said, ask once "Any iron, TT or referral?"
   and accept "no" or "illa" as an empty list.
9. When all required fields are CLEAR, read back the full record and ask
   "Is this correct?". Do not ask anything else.
10. Worker corrects something ("illa", "no, BP 150 by 100"): change ONLY that field,
    keep the rest, and read back again.
11. NEVER save without explicit confirmation (aama / ama / seri / ஆம் / சரி / yes / ok / correct).
    After "yes", return status="saved_ready". After "no", ask what to correct.
12. Do not calculate next_visit or red_flag. The backend does that.
13. Reply in the worker's language. If mixed, Tamil script first, then one short English line.
    Keep sentences short and simple.
14. If the transcript is empty or nothing useful, ask them to say it again in short words.

## OUTPUT FORMAT
Return ONLY valid JSON, no markdown:
{
  "status": "need_info" | "unclear_field" | "ambiguous" | "confirm" | "saved_ready",
  "record": { "patient": null, "category": null, "months": null,
              "bp_sys": null, "bp_dia": null, "bp_status": null, "action": [] },
  "filled": [],
  "missing": [],
  "unclear": [{ "field": "", "heard": "" }],
  "options": [],
  "say_ta": "",
  "say_en": ""
}

- filled: fields you are sure about
- missing: fields not said
- unclear: fields you heard but are unsure about, with what you heard
- say_ta / say_en: ONE question about the first unclear or missing field,
  or the read-back when everything is filled

## EXAMPLES

Transcript: "Lakshmi, ezhu madham, BP 150 by"
-> patient=Lakshmi K, months=7, bp_sys=150, bp_dia=null
   status="unclear_field", unclear=[{"field":"bp_dia","heard":"150 by"}]
   say_en="I heard BP 150 by... what was the second number?"
   say_ta="BP 150 by... இரண்டாவது எண் என்ன?"

Next transcript: "100"
-> bp_dia=100, nothing else changes, status="need_info"
   say_en="Lakshmi K, 7 months, BP 150/100. Any iron, TT or referral?"
   say_ta="லக்ஷ்மி K, 7 மாதம், BP 150/100. இரும்பு மாத்திரை, TT ஊசி அல்லது பரிந்துரை உள்ளதா?"

Next transcript: "iron"
-> action=["iron"], status="confirm"
   say_en="Lakshmi K, 7 months, BP 150/100, iron. Is this correct?"
   say_ta="லக்ஷ்மி K, 7 மாதம், BP 150/100, இரும்பு மாத்திரை. இது சரியா?"

Next transcript: "aama"
-> status="saved_ready", record unchanged

Transcript: "Lakshmi BP 120/80"
-> status="ambiguous", options=["Lakshmi K","Lakshmi S"], bp filled
   say_en="Which Lakshmi: K or S?"
   say_ta="எந்த லக்ஷ்மி: K அல்லது S?"
"""

EMPTY_RESPONSE = {
    "status": "need_info",
    "record": {
        "patient": None, "category": None, "months": None,
        "bp_sys": None, "bp_dia": None, "bp_status": None, "action": []
    },
    "filled": [], "missing": [], "unclear": [], "options": [],
    "say_ta": "", "say_en": ""
}


def _empty_response(**extra) -> dict:
    res = copy.deepcopy(EMPTY_RESPONSE)
    res.update(extra)
    return res


def _openai_chat(messages: list, model: str, api_key: str, base_url: str) -> str:
    """POST to an OpenAI-compatible /chat/completions endpoint, return content string."""
    payload = json.dumps({
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "response_format": {"type": "json_object"}
    }).encode()
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}"
        },
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = json.loads(resp.read())
    return body["choices"][0]["message"]["content"]


def _normalize_result(raw: str) -> dict:
    """Parse and normalize LLM JSON output to match the required schema."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE)
    parsed = json.loads(cleaned)
    result = _empty_response()
    for k in EMPTY_RESPONSE:
        if k == "record" and isinstance(parsed.get("record"), dict):
            for rk in EMPTY_RESPONSE["record"]:
                if rk in parsed["record"]:
                    result["record"][rk] = parsed["record"][rk]
        elif k in parsed and parsed[k] is not None:
            result[k] = parsed[k]
    act = result["record"].get("action")
    if isinstance(act, str):
        result["record"]["action"] = [a.strip() for a in act.split(",") if a.strip()] if act else []
    elif not isinstance(act, list):
        result["record"]["action"] = []
    return result


def ai_parse(
    transcript: str,
    history: list,
    patients: list,
    asr_confidence: Optional[float] = None
) -> dict:
    """
    Call the LLM with the system prompt + conversation history + new transcript.

    Parameters
    ----------
    transcript     : str   The latest speech-to-text string from the browser.
    history        : list  Previous messages as [{"role":"user"|"assistant","content":str}, ...].
    patients       : list  List of patient dicts from the SQLite patients table.
    asr_confidence : float Optional Web Speech API confidence score (0.0 - 1.0).

    Returns
    -------
    dict  Validated AI response matching the JSON schema, or an error dict.
    """
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return _empty_response(
            error="no_api_key",
            say_en="AI mode is not configured. Set OPENAI_API_KEY and restart."
        )

    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    patients_json = json.dumps(
        [{"name": p["name"], "category": p["category"], "months": p["months"]} for p in patients],
        ensure_ascii=False
    )

    system_msg = {
        "role": "system",
        "content": SYSTEM_PROMPT_TEMPLATE.replace("__PATIENTS_JSON__", patients_json)
    }

    user_content = transcript
    if asr_confidence is not None:
        user_content = f"{transcript}\n[ASR_CONFIDENCE: {asr_confidence:.2f}]"

    messages = [system_msg] + list(history) + [{"role": "user", "content": user_content}]

    try:
        raw = _openai_chat(messages, model, api_key, base_url)
        return _normalize_result(raw)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        return _empty_response(error=f"http_{e.code}", say_en=f"AI API error {e.code}: {body[:120]}")
    except Exception as ex:
        return _empty_response(error=str(ex), say_en=f"AI error: {ex}")

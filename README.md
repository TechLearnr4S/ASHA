# ASHA Voice Register
Speak a home visit; get a confirmed, structured record. Built for the Scaler x Wispr "India Runs on Voice" hackathon.

## Run
    docker compose up --build      # then open http://localhost:3000 in Chrome
No API keys or .env needed. Speech recognition and read-back use the browser's built-in Web Speech API (Chrome/Edge; mic needs localhost or HTTPS). A typing box works in any browser.

## Core flow
speak -> extract (name, months, BP, action) -> spoken read-back -> yes / "illa, <correction>" -> save, next-visit date, BP red flag -> end-of-day summary.

## Failure handling
Low ASR confidence -> "say it again" (2 retries) then typing/chips; silence -> gentle prompt; two matching names -> disambiguate by surname letter or months, else chips; missing fields asked one at a time; nothing saves without a spoken yes.

## Limits (honest)
Categories: pregnant, newborn, tb follow-up (demo rules).
<!-- All TB rules need verification against the national TB programme guidance and clinical sign-off before real use. -->
Rule-based extractor (Tamil script, Tanglish, English), not an LLM. Web Speech accuracy on noisy Tamil-English is untested with real ASHAs. No offline queue, no auth. Next-visit gaps and the 140/90 BP flag are demo values, not clinical advice.

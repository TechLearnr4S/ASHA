const $ = id => document.getElementById(id);

function emptyRecord() {
  return {
    patient: null,
    category: null,
    months: null,
    bp_sys: null,
    bp_dia: null,
    bp_status: null,
    action: "",
    iron: null,
    tt: null,
    referred: null
  };
}

function newRequestId() {
  if (window.crypto && typeof window.crypto.randomUUID === "function") return window.crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

const state = {
  patients: [],
  visits: [],
  summary: null,
  voiceState: "collecting_details", // collecting_details | awaiting_missing_field | awaiting_confirmation | correction_required | saving | completed
  pendingField: null,
  patientSuggestion: null,
  rec: emptyRecord(),
  clientRequestId: newRequestId(),
  misses: 0,
  isSaving: false,
  ttsEnabled: true,
  ttsMode: "on", // "on" | "tanglish" | "off"
  aiMode: false,
  aiAvailable: false,
  aiModel: "",
  aiHistory: [],
  aiLastStatus: null,
  activeSR: null,
  manualStop: false,
  lastProcessedText: "",
  lastProcessedAt: 0
};

const TITLES = {
  dashboard: "Dashboard",
  voice: "Voice Assistant",
  register: "Register Patient",
  patients: "Patients",
  visits: "Visit Records",
  highrisk: "High-Risk Cases",
  followups: "Follow-ups",
  reports: "Reports",
  settings: "Settings"
};

const P = {
  listen: ["விவரங்களைச் சொல்லுங்கள்", "Tell me the visit details", "Visit details sollunga", "विवरण बताइए", "Visit details bataiye", "ಭೇಟಿ ವಿವರಗಳನ್ನು ಹೇಳಿ", "Visit details heli"],
  retry: ["சத்தம் தெளிவாக இல்லை, மறுபடியும் சொல்லுங்கள்", "Not clear, please say it again", "Satham theliva illa, marupadiyum sollunga", "आवाज़ साफ नहीं है, कृपया फिर से बोलें", "Awaaz saaf nahi hai, phir se boliye", "ಶಬ್ದ ಸ್ಪಷ್ಟವಾಗಿಲ್ಲ, ಮತ್ತೊಮ್ಮೆ ಹೇಳಿ", "Sound clear illa, matte heli"],
  silent: ["கேட்டுக்கொண்டிருக்கிறேன், சொல்லுங்கள்", "I'm listening, please speak", "Kettukondirukken, sollunga", "मैं सुन रही हूँ, कृपया बोलें", "Main sun rahi hoon, boliye", "ಕೇಳುತ್ತಿದ್ದೇನೆ, ದಯವಿಟ್ಟು ಮಾತನಾಡಿ", "Keluthiddene, heli"],
  fix: ["எது தவறு? சரியானதை மட்டும் சொல்லுங்கள்", "What would you like to correct?", "Edhu thavaru? Sariyaanadhai mattum sollunga", "क्या बदलना है? सही जानकारी बोलें", "Kya badalna hai? Sahi jankari boliye", "ಏನು ಸರಿಪಡಿಸಬೇಕು? ಸರಿಯಾದುದನ್ನು ಹೇಳಿ", "Enu change madabeku? Correct aagi heli"],
  patient: ["நோயாளியின் பெயர் என்ன?", "Who is the patient?", "Patient peyar enna?", "मरीज़ का नाम क्या है?", "Patient ka naam kya hai?", "ರೋಗಿಯ ಹೆಸರು ಏನು?", "Patient hesaru enu?"],
  category: ["இவர் கர்ப்பிணியா அல்லது பிறந்த குழந்தையா?", "Is this patient pregnant or a newborn?", "Ivar karppama illa pirantha kulandhaiya?", "क्या यह गर्भवती हैं या नवजात शिशु है?", "Kya yeh garbhvati hain ya navjat shishu hai?", "ಇವರು ಗರ್ಭಿಣಿಯೇ ಅಥವಾ ನವಜಾತ ಶಿಶುವೇ?", "Ivaru garbhiniya athva maguva?"],
  months: ["எத்தனை மாதம் கர்ப்பம்?", "How many months pregnant?", "Ethana maasam karppam?", "गर्भावस्था के कितने महीने हैं?", "Garbhavastha ke kitne mahine hain?", "ಎಷ್ಟು ತಿಂಗಳ ಗರ್ಭಿಣಿ?", "Eshtu tingalu garbhini?"],
  bp: ["இரத்த அழுத்தம் (BP) எவ்வளவு?", "What is her blood pressure?", "BP evvalavu?", "ब्लड प्रेशर (BP) कितना है?", "BP kitna hai?", "ರಕ್ತದೊತ್ತಡ (BP) ಎಷ್ಟು?", "BP eshtu?"],
  iron: ["இரும்புச் சத்து மாத்திரை சாப்பிடுகிறாரா?", "Is she taking iron tablets?", "Iron tablet saapdurangala?", "क्या आयरन की गोली खा रही हैं?", "Iron ki goli kha rahi hain?", "ಕಬ್ಬಿಣದ ಮಾತ್ರೆ ತೆಗೆದುಕೊಳ್ಳುತ್ತಿದ್ದಾರೆಯೇ?", "Iron maatre tegothiddara?"],
  tt: ["TT ஊசி போட்டுக்கொண்டாரா?", "Has she received her TT injection?", "TT oosi pottacha?", "क्या TT का टीका लगवाया है?", "TT ka teeka lagwaya hai?", "TT ಚುಚ್ಚುಮದ್ದು ತೆಗೆದುಕೊಂಡಿದ್ದಾರೆಯೇ?", "TT chuchumaddu tegondidara?"],
  dose: ["மருந்து எடுத்தாரா?", "Did the patient take the medicine?", "Marundhu eduthaangala?", "क्या दवाई ली?", "Kya dawai li?", "ಔಷಧಿ ತೆಗೆದುಕೊಂಡಿದ್ದಾರೆಯೇ?", "Medicine tegondara?"],
  again: ["சேமிக்க 'ஆம்' அல்லது திருத்த 'இல்லை' என்று சொல்லுங்கள்", "Please say yes to save or no to correct", "Save panna aama illa thirutha illa sollunga", "सेव करने के लिए 'हाँ' या सुधारने के लिए 'नहीं' बोलें", "Save karne ke liye haan ya badalne ke liye nahi boliye", "ಸೇವ್ ಮಾಡಲು 'ಹೌದು' ಅಥವಾ ತಿದ್ದಲು 'ಇಲ್ಲ' ಎಂದು ಹೇಳಿ", "Save madoke haudu illa badlaisoke illa heli"]
};

const YES = /\b(yes|yeah|yep|yup|ok|okay|correct|aama|ama|aamam|aamaam|seri|sari|haan|han|ji|theek|thik|haudu|houdu)\b|ஆமாம்|ஆமா|ஆம்|எஸ்|யெஸ்|(?<!\S)சரி(?!\S)|हाँ|हां|जी|सही|ಹೌದು|ಹೂಂ|ಸರಿ/i;
const NO = /\b(no|nope|illa|illai|vendam|nahi|nahin|mat|beda)\b|இல்லை|இல்ல|வேண்டாம்|நோ|नहीं|नही|ಇಲ್ಲ|ಬೇಡ/i;
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;

// --- Helpers ---
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;"
  }[c]));
}

function localToday() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function toast(msg, type = "ok") {
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = msg;
  $("toastWrap").appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

async function api(url, opts) {
  const r = await fetch(url, opts);
  let data = null;
  try { data = await r.json(); } catch {}
  if (!r.ok) {
    const detail = (data && (data.detail || data.error)) || `HTTP ${r.status}`;
    throw new Error(detail);
  }
  return data;
}

const post = (url, body) => api(url, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body)
});

function setMicStatus(badgeLabel, badgeClass, statusText) {
  const b = $("micStateBadge");
  if (b) {
    b.textContent = badgeLabel;
    b.className = `badge ${badgeClass}`;
  }
  if (statusText !== undefined) $("voiceStatus").textContent = statusText;
}

const hasTa = () => window.speechSynthesis && speechSynthesis.getVoices().some(v => v.lang.startsWith("ta"));
const hasHi = () => window.speechSynthesis && speechSynthesis.getVoices().some(v => v.lang.startsWith("hi"));
const hasKn = () => window.speechSynthesis && speechSynthesis.getVoices().some(v => v.lang.startsWith("kn"));

function kannadaReadback(rec) {
  if (!rec || !rec.patient) return "";
  if (rec.category === "tb") {
    const toks = String(rec.action || "").split(",").map(s => s.trim()).filter(Boolean);
    const dose = toks.includes("taken") ? "ಮಾತ್ರೆ ತೆಗೆದುಕೊಂಡರು" : (toks.includes("missed") ? "ಮಾತ್ರೆ ತೆಗೆದುಕೊಳ್ಳಲಿಲ್ಲ" : "");
    const syms = toks.filter(t => t !== "taken" && t !== "missed");
    const parts = [dose, ...syms].filter(Boolean).join(", ");
    return `${rec.patient}, TB ಚಿಕಿತ್ಸೆ${parts ? ", " + parts : ""}. ಇದು ಸರಿಯೇ?`;
  }
  const bp = rec.bp_sys && rec.bp_dia ? `${rec.bp_sys}/${rec.bp_dia} (${rec.bp_status || ""})`.replace(" ()", "") : (rec.bp_status || "");
  const bpPart = bp ? `, BP ${bp}` : "";
  const who = rec.category === "pregnant" ? `${rec.months} ತಿಂಗಳ ಗರ್ಭಿಣಿ` : "ನವಜಾತ ಶಿಶು";
  const acts = [];
  if (rec.iron === true) acts.push("ಕಬ್ಬಿಣದ ಮಾತ್ರೆ");
  if (rec.tt === true) acts.push("TT ಚುಚ್ಚುಮದ್ದು");
  if (rec.referred === true) acts.push("ರೆಫರ್");
  const actPart = acts.length ? ", " + acts.join(", ") : "";
  return `${rec.patient}, ${who}${bpPart}${actPart}. ಇದು ಸರಿಯೇ?`;
}

function kanglishReadback(rec) {
  if (!rec || !rec.patient) return "";
  if (rec.category === "tb") {
    const toks = String(rec.action || "").split(",").map(s => s.trim()).filter(Boolean);
    const dose = toks.includes("taken") ? "medicine tegondaru" : (toks.includes("missed") ? "medicine tegondilla" : "");
    const syms = toks.filter(t => t !== "taken" && t !== "missed");
    const parts = [dose, ...syms].filter(Boolean).join(", ");
    return `${rec.patient}, TB treatment${parts ? ", " + parts : ""}. Idu sariya?`;
  }
  const bp = rec.bp_sys && rec.bp_dia ? `${rec.bp_sys} by ${rec.bp_dia} ${rec.bp_status || ""}`.trim() : (rec.bp_status || "");
  const bpPart = bp ? `, BP ${bp}` : "";
  const who = rec.category === "pregnant" ? `${rec.months} tingalu garbhini` : "navajata shishu";
  const acts = [];
  if (rec.iron === true) acts.push("iron maatre");
  if (rec.tt === true) acts.push("TT chuchumaddu");
  if (rec.referred === true) acts.push("refer");
  const actPart = acts.length ? ", " + acts.join(", ") : "";
  return `${rec.patient}, ${who}${bpPart}${actPart}. Idu sariya?`;
}

function hindiReadback(rec) {
  if (!rec || !rec.patient) return "";
  if (rec.category === "tb") {
    const toks = String(rec.action || "").split(",").map(s => s.trim()).filter(Boolean);
    const dose = toks.includes("taken") ? "दवाई ली" : (toks.includes("missed") ? "दवाई नहीं ली" : "");
    const syms = toks.filter(t => t !== "taken" && t !== "missed");
    const parts = [dose, ...syms].filter(Boolean).join(", ");
    return `${rec.patient}, TB इलाज${parts ? ", " + parts : ""}. क्या यह सही है?`;
  }
  const bp = rec.bp_sys && rec.bp_dia ? `${rec.bp_sys}/${rec.bp_dia} (${rec.bp_status || ""})`.replace(" ()", "") : (rec.bp_status || "");
  const bpPart = bp ? `, BP ${bp}` : "";
  const who = rec.category === "pregnant" ? `${rec.months} महीने गर्भवती` : "नवजात शिशु";
  const acts = [];
  if (rec.iron === true) acts.push("आयरन की गोली");
  if (rec.tt === true) acts.push("TT का टीका");
  if (rec.referred === true) acts.push("रेफर");
  const actPart = acts.length ? ", " + acts.join(", ") : "";
  return `${rec.patient}, ${who}${bpPart}${actPart}. क्या यह सही है?`;
}

function hinglishReadback(rec) {
  if (!rec || !rec.patient) return "";
  if (rec.category === "tb") {
    const toks = String(rec.action || "").split(",").map(s => s.trim()).filter(Boolean);
    const dose = toks.includes("taken") ? "dawai li" : (toks.includes("missed") ? "dawai nahi li" : "");
    const syms = toks.filter(t => t !== "taken" && t !== "missed");
    const parts = [dose, ...syms].filter(Boolean).join(", ");
    return `${rec.patient}, TB treatment${parts ? ", " + parts : ""}. Kya yeh sahi hai?`;
  }
  const bp = rec.bp_sys && rec.bp_dia ? `${rec.bp_sys} by ${rec.bp_dia} ${rec.bp_status || ""}`.trim() : (rec.bp_status || "");
  const bpPart = bp ? `, BP ${bp}` : "";
  const who = rec.category === "pregnant" ? `${rec.months} mahine garbhvati` : "navjat shishu";
  const acts = [];
  if (rec.iron === true) acts.push("iron ki goli");
  if (rec.tt === true) acts.push("TT ka teeka");
  if (rec.referred === true) acts.push("refer");
  const actPart = acts.length ? ", " + acts.join(", ") : "";
  return `${rec.patient}, ${who}${bpPart}${actPart}. Kya yeh sahi hai?`;
}

function tanglishReadback(rec) {
  if (!rec || !rec.patient) return "";
  if (rec.category === "tb") {
    const toks = String(rec.action || "").split(",").map(s => s.trim()).filter(Boolean);
    const dose = toks.includes("taken") ? "marundhu eduthaar" : (toks.includes("missed") ? "marundhu edukka villai" : "");
    const syms = toks.filter(t => t !== "taken" && t !== "missed");
    const parts = [dose, ...syms].filter(Boolean).join(", ");
    return `${rec.patient}, TB treatment${parts ? ", " + parts : ""}. Idhu sariya?`;
  }
  const bp = rec.bp_sys && rec.bp_dia ? `${rec.bp_sys} by ${rec.bp_dia} ${rec.bp_status || ""}`.trim() : (rec.bp_status || "");
  const bpPart = bp ? `, BP ${bp}` : "";
  const who = rec.category === "pregnant" ? `${rec.months} maasam karppam` : "pirantha kulandhai";
  const acts = [];
  if (rec.iron === true) acts.push("iron tablet");
  if (rec.tt === true) acts.push("TT oosi");
  if (rec.referred === true) acts.push("refer");
  const actPart = acts.length ? ", " + acts.join(", ") : "";
  return `${rec.patient}, ${who}${bpPart}${actPart}. Idhu sariya?`;
}

function say(p) {
  stopListening(true);
  const mode = state.ttsMode;
  const useTanglish = mode === "tanglish";
  const useHinglish = mode === "hinglish";
  const useKanglish = mode === "kanglish";
  const forceTamil = mode === "ta";
  const forceHindi = mode === "hi";
  const forceKannada = mode === "kn";
  const forceEnglish = mode === "en";
  const ta = !forceEnglish && !useTanglish && !useHinglish && !useKanglish && !forceHindi && !forceKannada && (forceTamil || hasTa());
  const hi = forceHindi;
  const kn = forceKannada;
  const spoken = useTanglish
    ? (p[2] || p[1])
    : useHinglish
      ? (p[4] || p[1])
      : useKanglish
        ? (p[6] || p[1])
        : hi
          ? (p[3] || p[1])
          : kn
            ? (p[5] || p[1])
            : (ta ? p[0] : p[1]);
  $("voiceStatus").textContent = spoken;
  if (!state.ttsEnabled || !window.speechSynthesis) return Promise.resolve();
  return new Promise(res => {
    let done = false;
    const finish = () => { if (!done) { done = true; res(); } };
    const u = new SpeechSynthesisUtterance(spoken);
    u.lang = kn ? "kn-IN" : (hi ? "hi-IN" : (ta ? "ta-IN" : "en-IN"));
    if (kn) {
      const knVoice = speechSynthesis.getVoices().find(v => v.lang.startsWith("kn"));
      if (knVoice) u.voice = knVoice;
    } else if (hi) {
      const hiVoice = speechSynthesis.getVoices().find(v => v.lang.startsWith("hi"));
      if (hiVoice) u.voice = hiVoice;
    } else if (ta) {
      const taVoice = speechSynthesis.getVoices().find(v => v.lang.startsWith("ta"));
      if (taVoice) u.voice = taVoice;
    }
    u.onend = finish;
    u.onerror = finish;
    // Safety fallback if browser speechSynthesis never fires onend
    setTimeout(finish, 4500);
    try {
      speechSynthesis.cancel();
      speechSynthesis.speak(u);
    } catch {
      finish();
    }
  });
}

function bpText(v) {
  if (!v) return "-";
  if (v.bp_sys && v.bp_dia) return `${v.bp_sys}/${v.bp_dia}`;
  return v.bp_status || "-";
}

// --- Navigation ---
function switchView(view) {
  document.querySelectorAll(".view").forEach(v => v.classList.remove("active"));
  document.querySelectorAll(".nav-item").forEach(b => b.classList.toggle("active", b.dataset.view === view));
  const target = $(`view-${view}`);
  if (target) target.classList.add("active");
  $("pageTitle").textContent = TITLES[view] || "ASHA Voice Register";
  $("sidebar").classList.remove("open");
  $("mobileBackdrop").classList.remove("open");
}

document.querySelectorAll("[data-view]").forEach(btn => {
  btn.addEventListener("click", () => switchView(btn.dataset.view));
});
document.querySelectorAll("[data-goto]").forEach(btn => {
  btn.addEventListener("click", () => switchView(btn.dataset.goto));
});
$("menuBtn").addEventListener("click", () => {
  $("sidebar").classList.toggle("open");
  $("mobileBackdrop").classList.toggle("open");
});
$("mobileBackdrop").addEventListener("click", () => {
  $("sidebar").classList.remove("open");
  $("mobileBackdrop").classList.remove("open");
});

// --- Data Loading ---
async function checkHealth() {
  try {
    const h = await api("/health");
    $("healthDot").className = h.ok ? "dot" : "dot off";
    $("healthText").textContent = h.ok ? "API Connected" : "API Offline";
  } catch {
    $("healthDot").className = "dot off";
    $("healthText").textContent = "API Unreachable";
  }
}

async function loadAll() {
  try {
    const [patients, visits, summary] = await Promise.all([
      api("/api/patients"),
      api("/api/visits"),
      api("/api/summary")
    ]);
    state.patients = patients;
    state.visits = visits;
    state.summary = summary;
    renderDashboard();
    renderPatients();
    renderVisits();
    renderHighRisk();
    renderFollowups();
    renderReports();
  } catch (e) {
    toast("Failed to load data from server: " + e.message, "err");
  }
}

// --- AI Mode Detection ---
function updateAiModeUI() {
  const badge = $("aiModeBadge");
  if (badge) {
    badge.textContent = state.aiMode ? `🤖 AI (${state.aiModel})` : "⚙️ Rule-Based";
    badge.className = state.aiMode ? "badge badge-teal" : "badge";
  }
  const toggle = $("aiModeToggle");
  if (toggle) {
    if (!state.aiAvailable) {
      toggle.textContent = "AI Mode (key not set)";
      toggle.disabled = true;
    } else {
      toggle.textContent = state.aiMode ? "Switch to Rule-Based" : "Switch to AI Mode";
      toggle.disabled = false;
    }
  }
}

async function detectAiMode() {
  try {
    const r = await api("/api/ai_mode");
    state.aiAvailable = Boolean(r.enabled);
    state.aiModel = r.model || "";
    state.aiMode = state.aiAvailable;
    updateAiModeUI();
  } catch {}
}

// --- Synchronized Form & Record State ---
function mergeRecord(baseRec, nextRec) {
  const out = { ...emptyRecord(), ...(baseRec || {}) };
  if (!nextRec) return out;
  for (const k of Object.keys(out)) {
    if (k === "action") continue;
    const v = nextRec[k];
    if (v !== undefined && v !== null && v !== "") {
      out[k] = v;
    }
  }
  // If qualitative BP was explicitly set without sys/dia, clear old sys/dia
  if ((nextRec.bp_status === "normal" || nextRec.bp_status === "high") && nextRec.bp_sys == null && nextRec.bp_dia == null && baseRec && nextRec !== baseRec) {
    // Only clear if nextRec explicitly chose qualitative status over numbers
    if (baseRec.bp_sys != null && nextRec.bp_sys === null && nextRec.bp_dia === null && nextRec.bp_status !== baseRec.bp_status) {
      out.bp_sys = null;
      out.bp_dia = null;
    }
  }
  // Normalize booleans & action string
  const acts = new Set(
    Array.isArray(nextRec.action)
      ? nextRec.action.filter(Boolean)
      : String(nextRec.action || out.action || "").split(",").map(s => s.trim()).filter(Boolean)
  );
  for (const k of ["iron", "tt", "referred"]) {
    if (nextRec[k] === true) { out[k] = true; acts.add(k); }
    else if (nextRec[k] === false) { out[k] = false; acts.delete(k); }
    else if (acts.has(k)) { out[k] = true; }
    else if (out[k] === true) acts.add(k);
  }
  out.action = ["iron", "tt", "referred"].filter(k => acts.has(k)).join(",");
  return out;
}

function renderSyncedSummary(rec) {
  if (rec.category === "tb") {
    const tokens = String(rec.action || "").split(",").map(s => s.trim()).filter(Boolean);
    const dose = tokens.find(t => t === "taken" || t === "missed") || "Pending";
    const syms = tokens.filter(t => t !== "taken" && t !== "missed");
    $("syncedSummary").innerHTML = `
      <strong>Live Record:</strong>
      Patient: <strong>${esc(rec.patient || "Pending")}</strong> ·
      Dose: <strong>${esc(dose)}</strong> ·
      Symptoms: <strong>${esc(syms.length ? syms.join(", ") : "None")}</strong>
    `;
    return;
  }
  const bp = rec.bp_sys && rec.bp_dia
    ? `${rec.bp_sys}/${rec.bp_dia}${rec.bp_status ? ` (${rec.bp_status})` : ""}`
    : (rec.bp_status || "Pending");
  const ironLabel = rec.iron === true ? "Yes" : (rec.iron === false ? "No" : "Pending");
  const ttLabel = rec.tt === true ? "Yes" : (rec.tt === false ? "No" : "Pending");
  const refLabel = rec.referred === true ? "Yes" : "No";
  $("syncedSummary").innerHTML = `
    <strong>Live Record:</strong>
    Patient: <strong>${esc(rec.patient || "Pending")}</strong> ·
    Category: <strong>${esc(rec.category || "Pending")}</strong>
    ${rec.category === "pregnant" ? `· Months: <strong>${rec.months ?? "Pending"}</strong>` : ""} ·
    BP: <strong>${esc(bp)}</strong> ·
    Iron: <strong>${ironLabel}</strong> ·
    TT: <strong>${ttLabel}</strong> ·
    Referral: <strong>${refLabel}</strong>
  `;
}

function applyRecordToForm(rec, badgeText) {
  $("parsedCard").hidden = false;
  $("edPatient").value = rec.patient || "";
  $("edCategory").value = rec.category || "";
  $("edMonths").value = rec.months != null ? rec.months : "";
  $("edBpSys").value = rec.bp_sys != null ? rec.bp_sys : "";
  $("edBpDia").value = rec.bp_dia != null ? rec.bp_dia : "";
  $("edBpStatus").value = rec.bp_status || "";

  $("edIron").checked = rec.iron === true;
  $("edIron").indeterminate = rec.iron === null;
  $("edIronText").textContent = rec.iron === true ? "Yes" : (rec.iron === false ? "No" : "Not set");

  $("edTt").checked = rec.tt === true;
  $("edTt").indeterminate = rec.tt === null;
  $("edTtText").textContent = rec.tt === true ? "Yes" : (rec.tt === false ? "No" : "Not set");

  $("edReferred").checked = rec.referred === true;
  $("edReferredText").textContent = rec.referred === true ? "Yes" : "No";

  if (badgeText) $("confBadge").textContent = badgeText;
  renderSyncedSummary(rec);
}

function syncRecordFromForm() {
  const sysVal = $("edBpSys").value !== "" ? Number($("edBpSys").value) : null;
  const diaVal = $("edBpDia").value !== "" ? Number($("edBpDia").value) : null;
  let bpStatus = $("edBpStatus").value || null;
  if (sysVal !== null && diaVal !== null && sysVal > diaVal && sysVal >= 60 && diaVal >= 30) {
    bpStatus = (sysVal >= 140 || diaVal >= 90) ? "high" : "normal";
    $("edBpStatus").value = bpStatus;
  }

  const ironVal = $("edIron").indeterminate ? null : $("edIron").checked;
  const ttVal = $("edTt").indeterminate ? null : $("edTt").checked;
  const refVal = $("edReferred").checked;

  $("edIronText").textContent = ironVal === true ? "Yes" : (ironVal === false ? "No" : "Not set");
  $("edTtText").textContent = ttVal === true ? "Yes" : (ttVal === false ? "No" : "Not set");
  $("edReferredText").textContent = refVal ? "Yes" : "No";

  const cat = $("edCategory").value || null;
  const acts = cat === "tb"
    ? String(state.rec.action || "").split(",").map(s => s.trim()).filter(t => ["taken", "missed", "cough", "fever", "weight_loss", "blood_sputum", "side_effects"].includes(t))
    : [];
  if (cat !== "tb") {
    if (ironVal === true) acts.push("iron");
    if (ttVal === true) acts.push("tt");
    if (refVal === true) acts.push("referred");
  }

  state.rec = {
    patient: $("edPatient").value.trim() || null,
    category: cat,
    months: $("edMonths").value !== "" ? Number($("edMonths").value) : null,
    bp_sys: sysVal,
    bp_dia: diaVal,
    bp_status: bpStatus,
    iron: ironVal,
    tt: ttVal,
    referred: refVal,
    action: acts.join(",")
  };
  renderSyncedSummary(state.rec);
  return state.rec;
}

["edPatient", "edCategory", "edMonths", "edBpSys", "edBpDia", "edBpStatus", "edIron", "edTt", "edReferred"].forEach(id => {
  const el = $(id);
  const evt = el.tagName === "SELECT" || el.type === "checkbox" ? "change" : "input";
  el.addEventListener(evt, () => {
    if (el.type === "checkbox") el.indeterminate = false;
    syncRecordFromForm();
  });
});

// --- AI-mode voice handler ---
async function handleTranscriptAI(text, conf) {
  state.aiHistory.push({ role: "user", content: text });
  setStep(3);
  setMicStatus("Processing...", "badge-warn", "Processing speech with AI...");
  try {
    const r = await post("/api/ai_parse", {
      transcript: text,
      history: state.aiHistory.slice(0, -1),
      asr_confidence: typeof conf === "number" ? conf : null
    });

    if (r.error) {
      state.aiHistory.pop();
      const errMsg = r.say_en || `AI parse error (${r.error})`;
      setMicStatus("Stopped", "badge-risk", errMsg);
      toast(errMsg, "err");
      return;
    }

    state.aiHistory.push({
      role: "assistant",
      content: JSON.stringify({
        status: r.status,
        record: r.record,
        filled: r.filled || [],
        missing: r.missing || [],
        unclear: r.unclear || [],
        options: r.options || [],
        say_ta: r.say_ta || "",
        say_en: r.say_en || ""
      })
    });
    state.aiLastStatus = r.status;

    if (r.record) {
      state.rec = mergeRecord(state.rec, r.record);
      applyRecordToForm(state.rec, (r.filled && r.filled.length) ? `Filled: ${r.filled.join(", ")}` : "Parsed");
    }

    $("chips").innerHTML = "";
    if (r.options && r.options.length) {
      $("chips").innerHTML = r.options.map(n => `<button class="chip">${esc(n)}</button>`).join("");
    }

    if (r.status === "saved_ready") {
      setStep(6);
      await saveCurrentVisit();
      return;
    }

    if (r.status === "confirm") {
      setStep(5);
      state.voiceState = "awaiting_confirmation";
      $("questionBox").hidden = true;
      $("confirmBox").hidden = false;
      $("readbackText").textContent = `${r.say_ta ? r.say_ta + " / " : ""}${r.say_en}`;
      setMicStatus("Awaiting Confirmation", "badge-warn", "Please say YES to save or NO to correct");
      await say([r.say_ta || r.say_en, r.say_en]);
      return listen();
    }

    state.voiceState = "awaiting_missing_field";
    $("confirmBox").hidden = true;
    $("questionBox").hidden = false;
    $("questionBox").textContent = r.say_en + (r.say_ta ? ` (${r.say_ta})` : "");
    setStep(4);
    setMicStatus("Waiting for Answer", "badge-teal", r.say_en);
    await say([r.say_ta || r.say_en, r.say_en]);
    listen();
  } catch (err) {
    state.aiHistory.pop();
    setMicStatus("Stopped", "badge-risk", "AI parse error: " + err.message);
    toast("AI parse error: " + err.message, "err");
  }
}

// --- Renderers ---
function renderBarChart(container, counts) {
  const entries = Object.entries(counts);
  if (!entries.length) { container.innerHTML = `<div class="empty">No visit data yet</div>`; return; }
  const max = Math.max(...entries.map(e => e[1]), 1);
  container.innerHTML = entries.map(([label, val]) => `
    <div class="bar-col">
      <span style="font-size:0.75rem;font-weight:600;">${esc(val)}</span>
      <div class="bar" style="height:${Math.max(10, Math.round((val / max) * 140))}px;"></div>
      <span class="bar-label">${esc(label.slice(5))}</span>
    </div>
  `).join("");
}

function renderDashboard() {
  const todayStr = localToday();
  const totalPatients = state.patients.length;
  const todaysVisits = state.visits.filter(v => (v.visit_date || todayStr) === todayStr).length;
  const pregnant = state.patients.filter(p => p.category === "pregnant").length;
  const highRisk = state.patients.filter(p => p.red_flag).length;
  const upcoming = state.summary ? state.summary.names.length : 0;

  $("dashKpis").innerHTML = `
    <div class="card kpi-card teal"><div class="kpi-label">Total Patients</div><div class="kpi-value">${totalPatients}</div><div class="kpi-sub">Registered in SQLite</div></div>
    <div class="card kpi-card"><div class="kpi-label">Today's Visits</div><div class="kpi-value">${todaysVisits}</div><div class="kpi-sub">Recorded today</div></div>
    <div class="card kpi-card"><div class="kpi-label">Pregnant Women</div><div class="kpi-value">${pregnant}</div><div class="kpi-sub">Active maternity care</div></div>
    <div class="card kpi-card risk"><div class="kpi-label">High-Risk Patients</div><div class="kpi-value">${highRisk}</div><div class="kpi-sub">BP ≥ 140/90 or high</div></div>
    <div class="card kpi-card"><div class="kpi-label">Upcoming Follow-ups</div><div class="kpi-value">${upcoming}</div><div class="kpi-sub">Due by tomorrow</div></div>
  `;

  const dateCounts = {};
  state.visits.slice().reverse().forEach(v => {
    const d = v.visit_date || todayStr;
    dateCounts[d] = (dateCounts[d] || 0) + 1;
  });
  renderBarChart($("dashTrendChart"), dateCounts);

  const normalCount = Math.max(0, totalPatients - highRisk);
  $("dashRiskChart").innerHTML = `
    <div style="display:flex;flex-direction:column;gap:14px;padding-top:8px;">
      <div>
        <div style="display:flex;justify-content:space-between;font-size:0.86rem;margin-bottom:6px;">
          <span>Normal / Stable</span><strong>${normalCount}</strong>
        </div>
        <div style="height:12px;background:var(--bg);border-radius:999px;overflow:hidden;">
          <div style="height:100%;width:${totalPatients ? (normalCount / totalPatients) * 100 : 0}%;background:var(--primary);"></div>
        </div>
      </div>
      <div>
        <div style="display:flex;justify-content:space-between;font-size:0.86rem;margin-bottom:6px;">
          <span>High-Risk (BP Flag)</span><strong>${highRisk}</strong>
        </div>
        <div style="height:12px;background:var(--bg);border-radius:999px;overflow:hidden;">
          <div style="height:100%;width:${totalPatients ? (highRisk / totalPatients) * 100 : 0}%;background:#DC2626;"></div>
        </div>
      </div>
    </div>
  `;

  $("dashRecentPatients").innerHTML = state.patients.slice(0, 5).map(p => `
    <div style="display:flex;justify-content:space-between;padding:10px 0;border-bottom:1px solid var(--border);">
      <div><strong>${esc(p.name)}</strong> <span class="badge badge-teal">${esc(p.category)}</span></div>
      <span class="kpi-sub">${p.category === "pregnant" ? `${esc(p.months)} mo` : "Newborn"}</span>
    </div>
  `).join("") || `<div class="empty">No patients yet</div>`;

  $("dashRecentVisits").innerHTML = state.visits.slice(0, 5).map(v => `
    <div style="display:flex;justify-content:space-between;padding:10px 0;border-bottom:1px solid var(--border);">
      <div><strong>${esc(v.patient)}</strong> · BP ${esc(bpText(v))}</div>
      ${v.red_flag ? `<span class="badge badge-risk">High Risk</span>` : `<span class="badge badge-ok">Normal</span>`}
    </div>
  `).join("") || `<div class="empty">No visits yet</div>`;
}

function renderPatients() {
  const q = $("patSearch").value.toLowerCase();
  const cat = $("patCatFilter").value;
  const risk = $("patRiskFilter").value;
  const rows = state.patients.filter(p => {
    if (q && !p.name.toLowerCase().includes(q)) return false;
    if (cat !== "all" && p.category !== cat) return false;
    if (risk === "risk" && !p.red_flag) return false;
    if (risk === "normal" && p.red_flag) return false;
    return true;
  });
  if (!rows.length) { $("patientsTable").innerHTML = `<div class="empty">No matching patients found</div>`; return; }
  $("patientsTable").innerHTML = `
    <table>
      <thead><tr><th>Name</th><th>Category</th><th>Months</th><th>Last BP</th><th>Risk</th><th>Visits</th><th>Action</th></tr></thead>
      <tbody>
        ${rows.map(p => `
          <tr>
            <td><strong>${esc(p.name)}</strong></td>
            <td><span class="badge badge-teal">${esc(p.category)}</span></td>
            <td>${p.category === "pregnant" ? esc(p.months) : "-"}</td>
            <td>${esc(bpText(p.last_visit))}</td>
            <td>${p.red_flag ? `<span class="badge badge-risk">High Risk</span>` : `<span class="badge badge-ok">Normal</span>`}</td>
            <td>${esc(p.visit_count)}</td>
            <td><button class="btn btn-sm view-patient-btn" data-patient="${esc(p.name)}">View</button></td>
          </tr>
        `).join("")}
      </tbody>
    </table>
  `;
}

function openPatientModal(name) {
  const p = state.patients.find(x => x.name === name);
  const pVisits = state.visits.filter(v => v.patient === name);
  if (!p) return;
  $("modalTitle").textContent = `${p.name} — Patient Profile`;
  $("modalBody").innerHTML = `
    <div class="parsed-grid" style="margin-top:0;">
      <div class="parsed-item"><label>Category</label><strong>${esc(p.category)}</strong></div>
      <div class="parsed-item"><label>Months</label><strong>${p.category === "pregnant" ? esc(p.months) : "N/A"}</strong></div>
      <div class="parsed-item"><label>Risk Status</label>${p.red_flag ? `<span class="badge badge-risk">High Risk</span>` : `<span class="badge badge-ok">Normal</span>`}</div>
    </div>
    <h3 class="card-title" style="margin:14px 0 8px;">Visit &amp; BP History</h3>
    ${pVisits.length ? `
      <table>
        <thead><tr><th>Date</th><th>BP</th><th>Actions</th><th>Next Visit</th><th>Status</th></tr></thead>
        <tbody>
          ${pVisits.map(v => `
            <tr>
              <td>${esc(v.visit_date || "-")}</td>
              <td>${esc(bpText(v))}</td>
              <td>${esc(v.action || "-")}</td>
              <td>${esc(v.next_visit || "-")}</td>
              <td>${v.red_flag ? `<span class="badge badge-risk">Flagged</span>` : `<span class="badge badge-ok">Normal</span>`}</td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    ` : `<div class="empty">No visits recorded yet</div>`}
  `;
  $("patientModal").classList.add("open");
}

$("patientsTable").addEventListener("click", e => {
  const btn = e.target.closest(".view-patient-btn");
  if (btn) openPatientModal(btn.dataset.patient);
});

$("closeModalBtn").addEventListener("click", () => $("patientModal").classList.remove("open"));
$("patientModal").addEventListener("click", e => { if (e.target === $("patientModal")) $("patientModal").classList.remove("open"); });

function renderVisits() {
  const q = $("visitSearch").value.toLowerCase();
  const rows = state.visits.filter(v => !q || (v.patient || "").toLowerCase().includes(q) || (v.action || "").toLowerCase().includes(q));
  if (!rows.length) { $("visitsTable").innerHTML = `<div class="empty">No visit records found</div>`; return; }
  // Privacy: TB is stigmatised; show only first name and a neutral "daily follow-up" label instead of "TB"
  $("visitsTable").innerHTML = `
    <table>
      <thead><tr><th>Patient</th><th>Category</th><th>Months</th><th>BP / Dose</th><th>Details / Symptoms</th><th>Next Visit</th><th>Status</th></tr></thead>
      <tbody>
        ${rows.map(v => {
          const isTb = v.category === "tb";
          const displayName = isTb ? (v.patient || "").split(" ")[0] : v.patient;
          const displayCat = isTb ? "daily follow-up" : (v.category || "-");
          const tokens = (v.action || "").split(",").map(s => s.trim()).filter(Boolean);
          const dose = isTb ? (tokens.find(t => t === "taken" || t === "missed") || "-") : bpText(v);
          const details = isTb ? (tokens.filter(t => t !== "taken" && t !== "missed").join(", ") || "-") : (v.action || "-");
          const flagLabel = isTb ? (v.red_flag ? `<span class="badge badge-risk">refer</span>` : `<span class="badge badge-ok">Normal</span>`) : (v.red_flag ? `<span class="badge badge-risk">High Risk</span>` : `<span class="badge badge-ok">Normal</span>`);
          return `
            <tr>
              <td><strong>${esc(displayName)}</strong></td>
              <td>${esc(displayCat)}</td>
              <td>${v.category === "pregnant" ? esc(v.months) : "-"}</td>
              <td>${esc(dose)}</td>
              <td>${esc(details)}</td>
              <td>${esc(v.next_visit || "-")}</td>
              <td>${flagLabel}</td>
            </tr>
          `;
        }).join("")}
      </tbody>
    </table>
  `;
}

function renderHighRisk() {
  const flagged = state.patients.filter(p => p.red_flag);
  if (!flagged.length) { $("highRiskTable").innerHTML = `<div class="empty">No high-risk cases currently flagged</div>`; return; }
  $("highRiskTable").innerHTML = `
    <table>
      <thead><tr><th>Patient</th><th>Last BP</th><th>Referral</th><th>Last Visit</th><th>Next Follow-up</th></tr></thead>
      <tbody>
        ${flagged.map(p => {
          const lv = p.last_visit || {};
          const referred = (lv.action || "").includes("referred");
          return `
            <tr>
              <td><strong>${esc(p.name)}</strong></td>
              <td><span class="badge badge-risk">${esc(bpText(lv))}</span></td>
              <td>${referred ? `<span class="badge badge-teal">Referred</span>` : `<span class="badge badge-warn">Not Referred</span>`}</td>
              <td>${esc(lv.visit_date || "-")}</td>
              <td>${esc(lv.next_visit || "-")}</td>
            </tr>
          `;
        }).join("")}
      </tbody>
    </table>
  `;
}

function renderFollowups() {
  if (state.summary) {
    $("summaryBanner").innerHTML = `
      <div><strong>Tamil:</strong> ${esc(state.summary.say[0])}</div>
      <div style="margin-top:4px;"><strong>English:</strong> ${esc(state.summary.say[1])}</div>
    `;
  }
  const todayStr = localToday();
  const latestByPatient = {};
  state.visits.forEach(v => { if (!latestByPatient[v.patient]) latestByPatient[v.patient] = v; });
  const rows = Object.values(latestByPatient).filter(v => v.next_visit);
  if (!rows.length) { $("followupsTable").innerHTML = `<div class="empty">No follow-ups scheduled</div>`; return; }
  $("followupsTable").innerHTML = `
    <table>
      <thead><tr><th>Patient</th><th>Category</th><th>Due Date</th><th>Status</th></tr></thead>
      <tbody>
        ${rows.map(v => {
          const overdue = v.next_visit < todayStr;
          return `
            <tr>
              <td><strong>${esc(v.patient)}</strong></td>
              <td>${esc(v.category || "-")}</td>
              <td>${esc(v.next_visit)}</td>
              <td>${overdue ? `<span class="badge badge-risk">Overdue</span>` : `<span class="badge badge-teal">Upcoming</span>`}</td>
            </tr>
          `;
        }).join("")}
      </tbody>
    </table>
  `;
}

function renderReports() {
  const total = state.visits.length;
  const pregVisits = state.visits.filter(v => v.category === "pregnant").length;
  const riskVisits = state.visits.filter(v => v.red_flag).length;
  $("reportKpis").innerHTML = `
    <div class="card kpi-card teal"><div class="kpi-label">Total Visits</div><div class="kpi-value">${total}</div></div>
    <div class="card kpi-card"><div class="kpi-label">Pregnancy Follow-ups</div><div class="kpi-value">${pregVisits}</div></div>
    <div class="card kpi-card risk"><div class="kpi-label">High-Risk Visits</div><div class="kpi-value">${riskVisits}</div></div>
  `;
  const todayStr = localToday();
  const dateCounts = {};
  state.visits.slice().reverse().forEach(v => {
    const d = v.visit_date || todayStr;
    dateCounts[d] = (dateCounts[d] || 0) + 1;
  });
  renderBarChart($("reportTrendChart"), dateCounts);

  const acts = { iron: 0, tt: 0, referred: 0 };
  state.visits.forEach(v => (v.action || "").split(",").forEach(a => { if (acts[a] !== undefined) acts[a]++; }));
  $("reportActionBreakdown").innerHTML = `
    <div style="display:flex;flex-direction:column;gap:12px;">
      <div>Iron Tablets: <strong>${acts.iron}</strong></div>
      <div>TT Injection: <strong>${acts.tt}</strong></div>
      <div>Referrals: <strong>${acts.referred}</strong></div>
    </div>
  `;
}

// --- Voice Assistant (Web Speech API + 6-State Machine) ---
function setStep(step) {
  document.querySelectorAll("#voiceStepper .step-pill").forEach(el => {
    const s = Number(el.dataset.step);
    el.classList.toggle("active", s === step);
    el.classList.toggle("done", s < step);
  });
}

function stopListening(silent = false) {
  if (state.activeSR) {
    const sr = state.activeSR;
    state.activeSR = null;
    sr.onresult = null;
    sr.onerror = null;
    sr.onend = null;
    try { sr.abort(); } catch {}
  }
  $("mic").classList.remove("listening");
  if (!silent) setMicStatus("Stopped", "", undefined);
}

function listen() {
  if (!SR) {
    setMicStatus("Unavailable", "badge-warn", "Web Speech API not supported in this browser. Use the typing box below.");
    return;
  }
  stopListening(true);
  state.manualStop = false;

  const r = new SR();
  state.activeSR = r;
  let finalized = false;
  let lastInterim = "";
  let lastConf = 1;

  r.lang = $("lang").value;
  r.continuous = false;
  r.interimResults = true;
  r.maxAlternatives = 1;

  $("mic").classList.add("listening");
  if (state.voiceState === "awaiting_confirmation") {
    setMicStatus("Listening (Yes/No)", "badge-warn", "Listening... Say Yes to save or No to correct");
  } else if (state.voiceState === "awaiting_missing_field" && state.pendingField) {
    setMicStatus("Listening", "badge-teal", $("questionBox").textContent || "Listening for your answer...");
  } else {
    setMicStatus("Listening", "badge-teal", "Listening... Speak clearly into the microphone");
  }
  if (state.voiceState === "collecting_details") setStep(1);

  r.onresult = e => {
    if (finalized) return;
    let transcript = "";
    let isFinal = false;
    let conf = 1;
    for (let i = e.resultIndex; i < e.results.length; i++) {
      transcript += e.results[i][0].transcript;
      if (e.results[i][0].confidence > 0) conf = e.results[i][0].confidence;
      if (e.results[i].isFinal) isFinal = true;
    }
    const clean = transcript.trim();
    if (!clean) return;
    lastInterim = clean;
    lastConf = conf;
    $("heard").textContent = clean;
    setStep(2);

    if (isFinal) {
      finalized = true;
      state.activeSR = null;
      $("mic").classList.remove("listening");
      handleTranscript(clean, conf);
    }
  };

  r.onerror = e => {
    if (state.activeSR === r) state.activeSR = null;
    $("mic").classList.remove("listening");
    if (e.error === "not-allowed" || e.error === "service-not-allowed") {
      finalized = true;
      setMicStatus("Blocked", "badge-risk", "Microphone blocked. Allow mic permission or use the typing box below.");
    } else if (e.error === "aborted") {
      finalized = true;
    }
  };

  r.onend = async () => {
    if (state.activeSR === r) state.activeSR = null;
    $("mic").classList.remove("listening");
    if (finalized || state.manualStop) return;

    // If browser ended recognition with an interim transcript but didn't fire isFinal, process it!
    if (lastInterim.trim()) {
      finalized = true;
      handleTranscript(lastInterim.trim(), lastConf);
      return;
    }

    if (++state.misses > 2) {
      setMicStatus("Stopped", "badge-warn", "No speech detected. Tap the microphone again or type below.");
      return;
    }
    await say(P.silent);
    if (!state.manualStop) listen();
  };

  try {
    r.start();
  } catch (err) {
    state.activeSR = null;
    $("mic").classList.remove("listening");
    setMicStatus("Stopped", "badge-risk", "Could not start microphone: " + err.message);
  }
}

async function handleTranscript(text, conf) {
  const clean = String(text || "").trim();
  if (!clean || state.voiceState === "saving") return;

  // Duplicate transcript suppression within 500ms
  const now = Date.now();
  if (clean === state.lastProcessedText && now - state.lastProcessedAt < 500) return;
  state.lastProcessedText = clean;
  state.lastProcessedAt = now;

  if (state.aiMode) {
    return handleTranscriptAI(clean, conf);
  }

  // Handle confirmation state BEFORE normal patient parsing
  if (state.voiceState === "awaiting_confirmation") {
    return confirmVoice(clean);
  }

  if (typeof conf === "number" && conf > 0 && conf < 0.6 && state.voiceState !== "awaiting_missing_field") {
    if (++state.misses > 2) {
      setMicStatus("Stopped", "badge-warn", "Audio unclear. Please type below or edit the form.");
      return;
    }
    setMicStatus("Repeat", "badge-warn", "Audio unclear, please say it again");
    await say(P.retry);
    return listen();
  }

  state.misses = 0;
  setStep(3);
  setMicStatus("Processing...", "badge-warn", "Extracting visit details...");

  // Always preserve any manual edits already made in the form
  const currentBase = $("parsedCard").hidden ? { ...state.rec } : { ...syncRecordFromForm() };
  if (state.patientSuggestion) currentBase.patient_suggestion = state.patientSuggestion;

  try {
    const r = await post("/api/parse", {
      transcript: clean,
      base: currentBase,
      guided: true,
      pending_field: state.pendingField
    });

    state.patientSuggestion = r.patient_suggestion || null;
    state.rec = mergeRecord(currentBase, r.record);
    const badgeLabel = r.confidence && r.confidence.patient
      ? `Match ${Math.round(r.confidence.patient * 100)}%`
      : "Parsed";
    applyRecordToForm(state.rec, badgeLabel);

    if (r.ambiguous && r.ambiguous.length) {
      state.voiceState = "awaiting_missing_field";
      state.pendingField = "patient";
      setStep(4);
      $("confirmBox").hidden = true;
      $("questionBox").hidden = false;
      $("questionBox").textContent = r.question ? r.question[1] : `Which one: ${r.ambiguous.join(" or ")}?`;
      $("chips").innerHTML = r.ambiguous.map(n => `<button class="chip">${esc(n)}</button>`).join("");
      setMicStatus("Waiting for Answer", "badge-teal", $("questionBox").textContent);
      const taAmb = `Endha ${r.ambiguous[0].split(" ")[0]}: ${r.ambiguous.join(" illa ")}?`;
      const hiAmb = `कौन ${r.ambiguous[0].split(" ")[0]}: ${r.ambiguous.join(" या ")}?`;
      const hingAmb = `Kaun ${r.ambiguous[0].split(" ")[0]}: ${r.ambiguous.join(" ya ")}?`;
      const knAmb = `ಯಾವ ${r.ambiguous[0].split(" ")[0]}: ${r.ambiguous.join(" ಅಥವಾ ")}?`;
      const kangAmb = `Yava ${r.ambiguous[0].split(" ")[0]}: ${r.ambiguous.join(" athva ")}?`;
      await say(r.question
        ? [r.question[0], r.question[1], taAmb, hiAmb, hingAmb, knAmb, kangAmb]
        : [r.ambiguous.join(" / ") + "?", r.ambiguous.join(" or ") + "?", taAmb, hiAmb, hingAmb, knAmb, kangAmb]);
      return listen();
    }

    // Bug 2: fuzzy-only patient match — show suggestion chips, ask worker to confirm
    if (r.patient_suggestion && r.patient_suggestion.candidates && r.patient_suggestion.candidates.length) {
      state.voiceState = "awaiting_missing_field";
      state.pendingField = "patient";
      setStep(4);
      $("confirmBox").hidden = true;
      $("questionBox").hidden = false;
      const heard = r.patient_suggestion.heard;
      const cand = r.patient_suggestion.candidates[0];
      $("questionBox").textContent = r.question ? r.question[1] : `I heard '${heard}'. Is this ${cand}, or a new patient?`;
      // Reuse existing chip renderer — two chips, same style as ambiguous names
      $("chips").innerHTML =
        `<button class="chip">Existing: ${esc(cand)}</button>` +
        `<button class="chip">New patient: ${esc(heard)}</button>`;
      setMicStatus("Waiting for Answer", "badge-teal", $("questionBox").textContent);
      const taSug = `${heard} endru kettadhu. Idhu ${cand}-aa, illa pudhusa?`;
      const hiSug = `मैंने '${heard}' सुना। क्या यह ${cand} हैं, या नया मरीज़?`;
      const hingSug = `Maine '${heard}' suna. Kya yeh ${cand} hain, ya naya patient?`;
      const knSug = `ನಾನು '${heard}' ಎಂದು ಕೇಳಿದೆ. ಇದು ${cand} ಅವರೇ, ಅಥವಾ ಹೊಸ ರೋಗಿಯೇ?`;
      const kangSug = `Nanu '${heard}' anta kelide. Idu ${cand} avara, athva hosa patient-aa?`;
      await say(r.question ? [r.question[0], r.question[1], taSug, hiSug, hingSug, knSug, kangSug] : [$("questionBox").textContent, $("questionBox").textContent, taSug, hiSug, hingSug, knSug, kangSug]);
      return listen();
    }

    $("chips").innerHTML = "";

    if ((r.unclear && r.unclear.length) || (r.missing && r.missing.length)) {
      state.voiceState = "awaiting_missing_field";
      state.pendingField = r.next_field || (r.unclear.length ? r.unclear[0].field : r.missing[0]);
      const q = r.question || P[state.pendingField] || P.listen;
      const pEntry = P[state.pendingField];
      const qWithModes = q.length >= 7 ? q : [
        q[0],
        q[1],
        (pEntry && pEntry[2]) || q[1],
        (pEntry && pEntry[3]) || q[1],
        (pEntry && pEntry[4]) || q[1],
        (pEntry && pEntry[5]) || q[1],
        (pEntry && pEntry[6]) || q[1]
      ];
      setStep(4);
      $("confirmBox").hidden = true;
      $("questionBox").hidden = false;
      $("questionBox").textContent = `${q[1]} (${q[0]})`;
      setMicStatus("Waiting for Answer", "badge-teal", q[1]);
      await say(qWithModes);
      return listen();
    }

    // All required + guided fields complete -> Read back and await YES/NO
    state.voiceState = "awaiting_confirmation";
    state.pendingField = null;
    setStep(5);
    $("questionBox").hidden = true;
    $("confirmBox").hidden = false;
    $("readbackText").textContent = `${r.say[0]} / ${r.say[1]}`;
    setMicStatus("Awaiting Confirmation", "badge-warn", "Please confirm: Say Yes to save or No to correct");
    await say([r.say[0], r.say[1], tanglishReadback(state.rec), hindiReadback(state.rec), hinglishReadback(state.rec), kannadaReadback(state.rec), kanglishReadback(state.rec)]);
    listen();
  } catch (err) {
    setMicStatus("Error", "badge-risk", "Failed to parse transcript: " + err.message);
    toast("Error parsing transcript: " + err.message, "err");
  }
}

async function confirmVoice(text) {
  const isYes = YES.test(text);
  const isNo = NO.test(text);

  if (isNo) {
    state.voiceState = "correction_required";
    state.pendingField = null;
    $("confirmBox").hidden = true;
    const remainder = text
      .replace(/\b(no|nope|illa|illai|vendam)\b|இல்லை|இல்ல|வேண்டாம்|நோ/gi, "")
      .replace(/^[,\s.]+|[,\s.]+$/g, "");
    if (remainder) {
      return handleTranscript(remainder, 1);
    }
    $("questionBox").hidden = false;
    $("questionBox").textContent = "What would you like to correct?";
    setMicStatus("Correction Mode", "badge-warn", "Say what you would like to correct");
    await say(P.fix);
    return listen();
  }

  if (isYes) {
    return saveCurrentVisit();
  }

  // If user directly spoke a correction (e.g. "BP 130 over 80" or "iron") without saying "no", apply it!
  if (/\d|bp|normal|high|iron|tt|refer|month|pregnant|newborn/i.test(text)) {
    state.voiceState = "correction_required";
    $("confirmBox").hidden = true;
    return handleTranscript(text, 1);
  }

  // Ambiguous response -> ask once clearly, do not save
  setMicStatus("Awaiting Confirmation", "badge-warn", "Please say Yes to save or No to correct");
  await say(P.again);
  listen();
}

async function saveCurrentVisit() {
  if (state.isSaving) return;
  const record = syncRecordFromForm();
  if (!record.patient) {
    toast("Patient name is required before saving", "err");
    setStep(4);
    return;
  }
  if (record.category === "pregnant" && (record.months === null || (record.bp_sys === null && !record.bp_status))) {
    toast("Months and BP are required for pregnant patients", "err");
    setStep(4);
    return;
  }

  state.isSaving = true;
  state.voiceState = "saving";
  stopListening(true);
  $("confirmSaveBtn").disabled = true;
  setStep(6);
  setMicStatus("Saving...", "badge-warn", "Saving confirmed visit...");

  try {
    const res = await post("/api/visits", {
      record,
      client_request_id: state.clientRequestId
    });
    state.voiceState = "completed";
    if (record.category === "tb") {
      const msgEn = res.referral_advised
        ? "Saved. Check again tomorrow. Please refer to the health centre."
        : "Saved. Check again tomorrow.";
      const msgTa = res.referral_advised
        ? "சேமிக்கப்பட்டது. நாளை மீண்டும் சரிபார்க்கவும். சுகாதார நிலையத்திற்கு பரிந்துரை செய்யவும்."
        : "சேமிக்கப்பட்டது. நாளை மீண்டும் சரிபார்க்கவும்.";
      toast(msgEn, res.referral_advised ? "err" : "ok");
      await say([msgTa, msgEn]);
    } else {
      toast(
        `Visit saved for ${record.patient}! Next visit: ${res.next_visit}${res.red_flag ? " (HIGH RISK)" : ""}`,
        res.red_flag ? "err" : "ok"
      );
    }
    resetVoice();
    await loadAll();
  } catch (err) {
    state.voiceState = "awaiting_confirmation";
    setMicStatus("Save Failed", "badge-risk", "Failed to save: " + err.message);
    toast("Failed to save visit: " + err.message, "err");
  } finally {
    state.isSaving = false;
    $("confirmSaveBtn").disabled = false;
  }
}

function resetVoice() {
  state.manualStop = true;
  stopListening(true);
  state.voiceState = "collecting_details";
  state.pendingField = null;
  state.patientSuggestion = null;
  state.rec = emptyRecord();
  state.clientRequestId = newRequestId();
  state.misses = 0;
  state.aiHistory = [];
  state.aiLastStatus = null;
  state.lastProcessedText = "";
  state.lastProcessedAt = 0;
  $("parsedCard").hidden = true;
  $("confirmBox").hidden = true;
  $("questionBox").hidden = true;
  $("questionBox").textContent = "";
  $("chips").innerHTML = "";
  $("syncedSummary").innerHTML = "";
  $("heard").textContent = "Live speech transcription will appear here...";
  setMicStatus("Stopped", "", "Tap the microphone and speak the home visit");
  setStep(1);
}

// --- Event Bindings ---
$("mic").addEventListener("click", async () => {
  if (state.activeSR) {
    state.manualStop = true;
    stopListening(false);
    $("voiceStatus").textContent = "Microphone stopped. Tap to resume without losing your details.";
    return;
  }
  state.misses = 0;
  state.manualStop = false;
  if (state.voiceState === "completed") resetVoice();
  if (state.voiceState === "collecting_details" && !state.rec.patient && !state.pendingField) {
    await say(P.listen);
  }
  listen();
});

$("aiModeToggle")?.addEventListener("click", () => {
  if (!state.aiAvailable) return;
  state.aiMode = !state.aiMode;
  resetVoice();
  updateAiModeUI();
  toast(state.aiMode ? `Switched to AI Mode (${state.aiModel})` : "Switched to Rule-Based Mode");
});

$("sendBtn").addEventListener("click", () => {
  const v = $("typed").value.trim();
  if (!v) return;
  $("heard").textContent = v;
  $("typed").value = "";
  handleTranscript(v, 1);
});

$("typed").addEventListener("keydown", e => { if (e.key === "Enter") $("sendBtn").click(); });

$("sampleBtn").addEventListener("click", () => {
  resetVoice();
  const s = "Lakshmi, ezhu madham, BP 150 by 100, iron tablet, TT injection";
  $("typed").value = s;
  $("heard").textContent = s;
  handleTranscript(s, 1);
});

$("resetVoiceBtn").addEventListener("click", resetVoice);
$("confirmSaveBtn").addEventListener("click", saveCurrentVisit);

$("correctBtn").addEventListener("click", async () => {
  state.voiceState = "correction_required";
  state.pendingField = null;
  $("confirmBox").hidden = true;
  $("questionBox").hidden = false;
  $("questionBox").textContent = "What would you like to correct?";
  setMicStatus("Correction Mode", "badge-warn", "Say or edit what you would like to correct");
  await say(P.fix);
  listen();
});

$("chips").addEventListener("click", e => {
  if (e.target.classList.contains("chip")) handleTranscript(e.target.textContent, 1);
});

$("regCat").addEventListener("change", e => {
  if (e.target.value === "newborn") {
    $("regMonths").value = 0;
    $("regMonths").disabled = true;
  } else {
    $("regMonths").disabled = false;
  }
});

$("registerForm").addEventListener("submit", async e => {
  e.preventDefault();
  const name = $("regName").value.trim();
  const category = $("regCat").value;
  const months = category === "newborn" ? 0 : Number($("regMonths").value || 0);
  if (!name) { toast("Patient name is required", "err"); return; }
  try {
    await post("/api/patients", { name, category, months });
    toast(`Patient "${name}" registered`);
    $("registerForm").reset();
    $("regMonths").disabled = false;
    await loadAll();
    switchView("patients");
  } catch (err) {
    toast("Failed to register patient: " + err.message, "err");
  }
});

$("patSearch").addEventListener("input", renderPatients);
$("patCatFilter").addEventListener("change", renderPatients);
$("patRiskFilter").addEventListener("change", renderPatients);
$("visitSearch").addEventListener("input", renderVisits);
$("playSummaryBtn").addEventListener("click", () => { if (state.summary) say(state.summary.say); });

$("lang").addEventListener("change", e => {
  if ($("setDefaultLang")) $("setDefaultLang").value = e.target.value;
});
$("setDefaultLang").addEventListener("change", e => {
  $("lang").value = e.target.value;
  toast("Default language updated");
});
$("setTts").addEventListener("change", e => {
  state.ttsMode = e.target.value;
  state.ttsEnabled = state.ttsMode !== "off";
  if (state.ttsMode === "ta") {
    toast(hasTa() ? "TTS set to Tamil (ta-IN)" : "TTS set to Tamil (note: no ta-IN browser voice detected)", hasTa() ? "ok" : "err");
  } else if (state.ttsMode === "hi") {
    toast(hasHi() ? "TTS set to Hindi (hi-IN)" : "TTS set to Hindi (note: no hi-IN browser voice detected)", hasHi() ? "ok" : "err");
  } else if (state.ttsMode === "kn") {
    toast(hasKn() ? "TTS set to Kannada (kn-IN)" : "TTS set to Kannada (note: no kn-IN browser voice detected)", hasKn() ? "ok" : "err");
  } else if (state.ttsMode === "kanglish") {
    toast("TTS set to Kanglish (en-IN)");
  } else if (state.ttsMode === "hinglish") {
    toast("TTS set to Hinglish (en-IN)");
  } else if (state.ttsMode === "en") {
    toast("TTS set to English (en-IN)");
  } else {
    toast(state.ttsMode === "tanglish" ? "TTS set to Tanglish (en-IN)" : `TTS ${state.ttsEnabled ? "enabled" : "muted"}`);
  }
});
$("checkApiBtn").addEventListener("click", async () => { await checkHealth(); toast("API health checked"); });
$("refreshAllBtn").addEventListener("click", async () => { await loadAll(); toast("Data refreshed"); });

// Init
if ($("setDefaultLang")) $("setDefaultLang").value = $("lang").value;
checkHealth();
detectAiMode();
loadAll();

import re
import secrets
import uuid
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(title="PaisaSaathi Demo API", version="0.2.0")

# Local development origins only. Docker deployment can use the same local web UI.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class VoiceRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    language: str = "hi-IN"
    # New and optional: the old frontend does not send it, and that is fine.
    session_id: Optional[str] = Field(default=None, max_length=64)


class VoiceReply(BaseModel):
    intent: str
    response: str
    demo: bool = True
    # New and optional fields. The current frontend simply ignores them.
    session_id: Optional[str] = None
    flow_step: Optional[str] = None
    sample_reference: Optional[str] = None


# ---------------------------------------------------------------------------
# Mock failed-payment complaint flow (demo only, temporary in-memory data).
# Nothing here contacts a bank. Everything is lost when the server restarts.
# ---------------------------------------------------------------------------

SESSIONS: dict[str, dict] = {}
MAX_SESSIONS = 200

# --- Detecting "failed or missing payment" messages (English, Hindi, Hinglish) ---
COMPLAINT_WORDS = {"complaint", "complain", "शिकायत"}

# Clear failure words: these start the flow on their own.
FAILED_WORDS = {
    "failed", "fail", "failure", "declined", "unsuccessful",
    "फेल", "फ़ेल", "फेल्ड", "असफल", "विफल",
}

# Weaker hints: these only count when a money word is also present.
WEAK_FAILED_WORDS = {"pending", "stuck", "पेंडिंग"}

MONEY_WORDS = {
    "payment", "paise", "paisa", "money", "upi", "transaction", "amount", "refund", "transfer",
    "पेमेंट", "पैसे", "पैसा", "भुगतान", "यूपीआई", "ट्रांजैक्शन", "ट्रांजेक्शन", "लेनदेन", "रिफंड",
}

# "Not / no" words, and "arrived / received / happened" words.
NOT_WORDS = {
    "not", "isnt", "wasnt", "never", "cant", "couldnt",
    "didnt", "hasnt", "havent",
    "nahi", "nahin", "nhi", "नहीं", "नही",
}
ARRIVED_WORDS = {
    "received", "receive", "arrived", "arrive", "reached", "credited",
    "mile", "mila", "mili", "pahuncha", "pahunche", "pahunchi", "pahucha", "pohcha",
    "aaya", "aaye", "aayi", "hua", "hui", "hue",
    "मिले", "मिला", "मिली", "पहुँचा", "पहुंचा", "पहुँचे", "पहुंचे", "पहुँची", "पहुंची",
    "आया", "आए", "आये", "आई", "हुआ", "हुई", "हुए",
}
PAST_NOT_WORDS = {"didnt", "hasnt", "havent"}
GET_WORDS = {"get", "got"}


def split_into_words(text: str) -> set[str]:
    """Lowercase the text, drop punctuation, and return the set of words."""
    text = text.lower().replace("'", "").replace("’", "")  # didn't -> didnt
    for ch in ".,!?;:।\"()-/":
        text = text.replace(ch, " ")
    return set(text.split())


def looks_like_failed_payment(text: str) -> bool:
    words = split_into_words(text)

    if words & COMPLAINT_WORDS or words & FAILED_WORDS:
        return True

    if not words & MONEY_WORDS:
        return False  # no money word, so this is not a payment problem

    if words & WEAK_FAILED_WORDS:
        return True

    never_arrived = bool(words & NOT_WORDS and words & ARRIVED_WORDS)
    didnt_get_it = bool(words & PAST_NOT_WORDS and words & GET_WORDS)
    return never_arrived or didnt_get_it
CANCEL_WORDS = {"cancel", "stop", "रद्द", "कैंसिल"}
NO_WORDS = {"no", "nahi", "nahin", "नहीं", "नही"}
YES_WORDS = {
    "yes", "confirm", "confirmed", "ok", "okay", "correct", "haan", "han", "sahi",
    "हाँ", "हां", "हा", "जी", "ठीक", "सही", "पुष्टि", "कन्फर्म",
}

# Numbers with 6+ digits, or words like OTP / PIN / password, are never stored.
SENSITIVE_RE = re.compile(
    r"\d{6,}|\b(otp|pin|password|cvv)\b|ओटीपी|पिन|पासवर्ड|सीवीवी",
    re.IGNORECASE,
)


def words_in(text: str) -> set[str]:
    return {w.strip(".,!?।\"'") for w in text.lower().split()}


def flow_reply(sid: str, step: str, hindi: bool, hi: str, en: str, ref: Optional[str] = None) -> VoiceReply:
    return VoiceReply(
        intent="failed_payment_flow",
        response=hi if hindi else en,
        session_id=sid,
        flow_step=step,
        sample_reference=ref,
    )


def start_session(sid: str) -> None:
    if len(SESSIONS) >= MAX_SESSIONS:
        SESSIONS.pop(next(iter(SESSIONS)))  # drop the oldest one
    SESSIONS[sid] = {"step": "awaiting_description", "description": "", "day": ""}


def run_complaint_step(sid: str, state: dict, text: str, hindi: bool) -> VoiceReply:
    step = state["step"]
    words = words_in(text)

    # Cancel is always allowed. "No" counts as cancel only at the confirm step.
    if words & CANCEL_WORDS or (step == "awaiting_confirm" and words & NO_WORDS):
        SESSIONS.pop(sid, None)
        return flow_reply(
            sid, "cancelled", hindi,
            "ठीक है, डेमो शिकायत रद्द कर दी गई। कुछ भी सहेजा या भेजा नहीं गया है।",
            "Okay, the demo complaint was cancelled. Nothing was saved or sent.",
        )

    # Never keep anything that looks like an OTP, PIN, password or long number.
    if SENSITIVE_RE.search(text):
        return flow_reply(
            sid, step, hindi,
            "कृपया अकाउंट नंबर, पिन, पासवर्ड या ओटीपी न बोलें। मैंने इसे सहेजा नहीं है। "
            "कृपया इसके बिना दोबारा बताइए, या 'रद्द' बोलें।",
            "Please do not say account numbers, PINs, passwords, or OTPs. I did not save that. "
            "Please say it again without those, or say 'cancel'.",
        )

    if step == "awaiting_description":
        state["description"] = text.strip()[:150]
        state["step"] = "awaiting_day"
        return flow_reply(
            sid, "awaiting_day", hindi,
            "धन्यवाद। यह लगभग किस दिन हुआ? जैसे 'कल' या 'पिछले सोमवार'।",
            "Thanks. Roughly which day did this happen? For example, 'yesterday' or 'last Monday'.",
        )

    if step == "awaiting_day":
        state["day"] = text.strip()[:60]
        state["step"] = "awaiting_confirm"
        desc, day = state["description"], state["day"]
        return flow_reply(
            sid, "awaiting_confirm", hindi,
            f"डेमो के लिए मैंने यह नोट किया: {desc}। दिन: {day}। "
            "नमूना संदर्भ संख्या के लिए 'पुष्टि' बोलें, या रोकने के लिए 'रद्द' बोलें। बैंक को कुछ नहीं भेजा जाएगा।",
            f"Here is what I noted for this demo: {desc}. Day: {day}. "
            "Say 'confirm' to get a sample reference number, or 'cancel' to stop. Nothing will be sent to any bank.",
        )

    # step == "awaiting_confirm"
    if words & YES_WORDS:
        ref = f"DEMO-{secrets.token_hex(3).upper()}"
        SESSIONS.pop(sid, None)
        return flow_reply(
            sid, "done", hindi,
            f"डेमो पूरा हुआ। यह सिर्फ़ एक नमूना संदर्भ संख्या है: {ref}। यह असली नहीं है और बैंक को कुछ नहीं भेजा गया है। "
            "असली शिकायत के लिए अपने बैंक की आधिकारिक हेल्पलाइन या शाखा से संपर्क करें।",
            f"Demo complete. This is only a SAMPLE reference number: {ref}. It is not real, and nothing was sent to any bank. "
            "For a real complaint, please contact your bank's official helpline or branch.",
            ref,
        )
    return flow_reply(
        sid, "awaiting_confirm", hindi,
        "कृपया 'पुष्टि' या 'रद्द' बोलें।",
        "Please say 'confirm' or 'cancel'.",
    )


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "mock-demo"}


@app.post("/api/voice/respond", response_model=VoiceReply)
def respond(payload: VoiceRequest) -> VoiceReply:
    """Return a safe, deterministic demo reply. No bank systems are contacted."""
    text = payload.text.lower()
    hindi = payload.language.lower().startswith("hi")
    sid = payload.session_id or uuid.uuid4().hex

    # 1) Already in the complaint flow? Continue it.
    state = SESSIONS.get(sid)
    if state is not None:
        return run_complaint_step(sid, state, payload.text, hindi)

    # 2) Message looks like a failed-payment complaint? Start the flow.
    if looks_like_failed_payment(payload.text):
        start_session(sid)
        return flow_reply(
            sid, "awaiting_description", hindi,
            "यह सिर्फ़ एक डेमो है, कोई असली शिकायत दर्ज नहीं होगी। कृपया बताइए, भुगतान के साथ क्या हुआ? "
            "अकाउंट नंबर, पिन, पासवर्ड या ओटीपी न बोलें।",
            "This is only a demo, and no real complaint will be filed. Please tell me what happened with your payment. "
            "Do not say account numbers, PINs, passwords, or OTPs.",
        )

    # 3) Otherwise: the original Phase 1 behavior, unchanged.
    if any(word in text for word in ("upi", "transaction", "कट", "gaya", "gaye", "पैसे")):
        intent = "transaction_help"
        response = (
            "यह एक डेमो है। मैं आपकी बात समझ रहा हूँ। असली बैंक शिकायत दर्ज नहीं हुई है। "
            "कृपया बैंक की आधिकारिक हेल्पलाइन या शाखा से संपर्क करें।"
            if hindi else
            "This is a demo. I understand you need transaction help, but no real bank complaint was filed. Please contact your bank through its official helpline or branch."
        )
    elif any(word in text for word in ("balance", "बैलेंस", "शेष राशि")):
        intent = "balance_question"
        response = (
            "यह डेमो बैंक बैलेंस नहीं देख सकता। कृपया अपने बैंक का आधिकारिक ऐप, हेल्पलाइन या शाखा इस्तेमाल करें।"
            if hindi else
            "This demo cannot view your bank balance. Please use your bank's official app, helpline, or branch."
        )
    else:
        intent = "general_help"
        response = (
            "नमस्ते! मैं पैसा साथी का डेमो हूँ। मैं अभी असली बैंक जानकारी नहीं देख सकता। आप लेन-देन की मदद के बारे में पूछ सकते हैं।"
            if hindi else
            "Hello! I am the PaisaSaathi demo. I cannot access real bank information yet. You can ask me about transaction help."
        )

    return VoiceReply(intent=intent, response=response, session_id=sid)
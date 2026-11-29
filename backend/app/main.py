import re
import secrets
import uuid
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from app.language import detect_language
from app.router import SMS_WORDS, route_request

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
    # "hi" (Hindi/Hinglish) or "en". The frontend will use it to pick the speaking voice.
    reply_language: Optional[str] = None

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
# ---------------------------------------------------------------------------
# Mock DBT / pension / subsidy status conversation (demo only).
# It never reads real records. The example it offers is fictional.
# ---------------------------------------------------------------------------

BENEFIT_WORDS = {
    "pension", "dbt", "subsidy", "kisan", "scholarship",
    "पेंशन", "डीबीटी", "सब्सिडी", "किसान", "छात्रवृत्ति",
}
STATUS_WORDS = {
    "status", "kab", "when", "aaya", "aayi", "aaye", "payment", "paisa", "paise",
    "installment", "kist", "check",
    "स्थिति", "कब", "आया", "आई", "आए", "भुगतान", "पेमेंट", "पैसे", "पैसा", "किस्त",
}
EXAMPLE_YES_WORDS = YES_WORDS | {
    "sure", "yeah", "yep", "show", "dikhao", "dikhaiye", "batao", "bataiye",
    "दिखाओ", "दिखाइए", "बताओ", "बताइए",
}
BENEFIT_SENSITIVE_RE = re.compile(
    SENSITIVE_RE.pattern + r"|aadhaar|aadhar|आधार",
    re.IGNORECASE,
)


def looks_like_benefit_status(text: str) -> bool:
    words = split_into_words(text)
    return bool(words & BENEFIT_WORDS and words & STATUS_WORDS)


def benefit_reply(sid: str, step: str, hindi: bool, hi: str, en: str) -> VoiceReply:
    return VoiceReply(
        intent="benefit_status_flow",
        response=hi if hindi else en,
        session_id=sid,
        flow_step=step,
    )


def start_benefit_session(sid: str) -> None:
    if len(SESSIONS) >= MAX_SESSIONS:
        SESSIONS.pop(next(iter(SESSIONS)))  # drop the oldest one
    SESSIONS[sid] = {"flow": "benefit", "step": "awaiting_example_choice"}


def run_benefit_step(sid: str, state: dict, text: str, hindi: bool) -> VoiceReply:
    words = words_in(text)

    # Never keep anything that looks like Aadhaar, OTP, PIN, password or a long number.
    if BENEFIT_SENSITIVE_RE.search(text):
        return benefit_reply(
            sid, state["step"], hindi,
            "कृपया आधार, अकाउंट नंबर, पिन, पासवर्ड या ओटीपी न बोलें। मैंने इसे सहेजा नहीं है। "
            "काल्पनिक उदाहरण सुनने के लिए 'हाँ' बोलें, या रोकने के लिए 'नहीं' बोलें।",
            "Please do not say Aadhaar, account numbers, PINs, passwords, or OTPs. I did not save that. "
            "Say 'yes' to hear a fictional example, or 'no' to stop.",
        )

    # "No" and "cancel" are checked first, so "not okay" does not count as yes.
    if words & NO_WORDS or words & CANCEL_WORDS:
        SESSIONS.pop(sid, None)
        return benefit_reply(
            sid, "ended", hindi,
            "ठीक है, कोई बात नहीं। मैंने कोई उदाहरण नहीं दिखाया और कुछ भी सहेजा नहीं गया है। "
            "अपनी असली भुगतान स्थिति के लिए कृपया योजना के आधिकारिक पोर्टल, अपने बैंक या स्थानीय कार्यालय से संपर्क करें। धन्यवाद!",
            "Okay, no problem. I did not show any example and nothing was saved. "
            "For your real payment status, please use the official scheme portal, your bank, or your local office. Take care!",
        )

    if words & EXAMPLE_YES_WORDS:
        SESSIONS.pop(sid, None)
        return benefit_reply(
            sid, "example_shown", hindi,
            "यह एक काल्पनिक उदाहरण है, आपका असली भुगतान नहीं है। मान लीजिए आशा नाम की एक काल्पनिक महिला की "
            "1,500 रुपये की नमूना पेंशन, एक काल्पनिक तारीख, यानी 5 तारीख को, 'जमा' दिखती है। "
            "आपकी असली स्थिति अलग हो सकती है। असली स्थिति के लिए योजना के आधिकारिक पोर्टल, अपने बैंक या स्थानीय कार्यालय से संपर्क करें।",
            "This is a FICTIONAL example, not your actual payment. Imagine a made-up person named Asha, "
            "whose sample pension of 1,500 rupees shows as 'credited' on a made-up date, the 5th. "
            "Your real status may be different. To check your real payment, use the official scheme portal, "
            "your bank, or your local office.",
        )

    return benefit_reply(
        sid, "awaiting_example_choice", hindi,
        "क्या आप एक काल्पनिक उदाहरण सुनना चाहेंगे? कृपया 'हाँ' या 'नहीं' बोलें।",
        "Would you like to hear a fictional example? Please say 'yes' or 'no'.",
    )
# ---------------------------------------------------------------------------
# SMS interpreter (demo only). Simple local keyword rules.
# No AI service is used. Pasted messages are never saved, logged, or sent anywhere.
# ---------------------------------------------------------------------------

class SmsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    lang: Optional[str] = Field(default=None, max_length=5)  # "hi" or "en"

class SmsReply(BaseModel):
    category: str
    risk: str  # "high", "caution", "info" or "unknown"
    title: str
    explanation: str
    advice: list[str]
    disclaimer: str
    reply_language: Optional[str] = None
    spoken_text: Optional[str] = None  # a short version for reading aloud
    demo: bool = True


SMS_DISCLAIMER = (
    "This is a demo that uses simple keyword rules. It cannot verify whether a message is genuine. "
    "To be sure, check through your bank's official app, helpline, or branch."
)
SMS_NEVER_SHARE = "Never share your OTP, PIN, password, or card details with anyone, even if they say they are from the bank."
SMS_CHECK_OFFICIAL = (
    "Check through your bank's official app, the helpline number printed on your card or passbook, or your branch. "
    "Do not use phone numbers or links given in the message."
)

# English words use \b so "pin" does not match inside "shipping".
# Hindi words are plain text, because \b does not work reliably with Devanagari.
SMS_LINK_RE = re.compile(
    r"https?://|www\.|\b[a-z0-9-]+\.(?:com|in|xyz|top|info|link|ly|apk|cc|club|online|site)\b",
    re.IGNORECASE,
)
SMS_PUSHY_RE = re.compile(
    r"\b(?:urgent|urgently|immediately|expire|expires|expired|blocked|block|suspended|suspend|"
    r"deactivated|kyc|update|verify|claim|prize|reward|lottery|winner|last chance)\b"
    r"|ब्लॉक|बंद|अपडेट|तुरंत|इनाम",
    re.IGNORECASE,
)
SMS_ASK_SECRET_RE = re.compile(
    r"\b(?:share|send|give|tell|provide|enter|submit|reply|forward|confirm|verify)\b[^.\n]{0,40}"
    r"\b(?:otp|pin|password|cvv|passcode|card number|account number)\b"
    r"|\b(?:otp|pin|password|cvv)\b[^.\n]{0,30}\b(?:share|send|bhejo|bhejiye|batao|bataiye)\b"
    r"|(?:ओटीपी|पिन|पासवर्ड|सीवीवी)[^।.\n]{0,30}(?:बताएं|बताइए|बताओ|भेजें|भेजिए|भेजो|शेयर)",
    re.IGNORECASE,
)
SMS_WARNING_RE = re.compile(
    r"\bdo not\b|\bdon.?t\b|\bnever\b|न बताएं|न बताइए|साझा न|किसी को नहीं",
    re.IGNORECASE,
)
SMS_OTP_RE = re.compile(r"\botp\b|\bone[- ]time (?:password|pin)\b|ओटीपी", re.IGNORECASE)
SMS_DBT_RE = re.compile(
    r"\b(?:dbt|pension|subsidy|kisan|scholarship|pfms|direct benefit|nrega|mgnrega)\b"
    r"|पेंशन|डीबीटी|सब्सिडी|किसान|छात्रवृत्ति",
    re.IGNORECASE,
)
SMS_DEBIT_RE = re.compile(
    r"\b(?:debited|debit|withdrawn|withdrawal|spent|deducted|paid|sent|kat gaye|kata|kate)\b"
    r"|डेबिट|कट गए|कटे|निकाले|निकासी",
    re.IGNORECASE,
)
SMS_CREDIT_RE = re.compile(
    r"\b(?:credited|credit|received|deposited|deposit|jama)\b|क्रेडिट|जमा|प्राप्त",
    re.IGNORECASE,
)


def sms_result(category: str, risk: str, title: str, explanation: str, advice: list[str]) -> SmsReply:
    return SmsReply(
        category=category,
        risk=risk,
        title=title,
        explanation=explanation,
        advice=advice,
        disclaimer=SMS_DISCLAIMER,
    )
def asks_for_secret(text: str) -> bool:
    """True if any single sentence asks for an OTP, PIN, password or similar
    and is not itself a warning (like "Never share your OTP")."""
    for sentence in re.split(r"[.!?।;\n]+", text):
        if SMS_ASK_SECRET_RE.search(sentence) and not SMS_WARNING_RE.search(sentence):
            return True
    return False

def explain_sms(text: str) -> SmsReply:
    """Classify the message with simple rules. The text is never stored or repeated."""
    has_link = bool(SMS_LINK_RE.search(text))

    # 1) A sentence asks you to share an OTP, PIN, password or similar.
    #    Each sentence is checked on its own, so a "never share your OTP" warning
    #    in one sentence cannot hide a real request in another.
    if asks_for_secret(text):
        return sms_result(
            "secret_request", "high", "Asks for a secret code or PIN",
            "This message appears to ask you to share an OTP, PIN, password, or similar secret. "
            "Real banks and government offices do not ask for these by SMS or phone. "
            "This is a common sign of a scam.",
            [
                SMS_NEVER_SHARE,
                "Do not reply to this message.",
                SMS_CHECK_OFFICIAL,
            ],
        )

    # 2) The message contains a link.
    if has_link:
        if SMS_PUSHY_RE.search(text):
            return sms_result(
                "suspicious_link", "high", "Link with an urgent or pressuring message",
                "This message contains a link and uses urgent or pressuring words, such as a block, "
                "expiry, update, or prize. Scam messages often work this way to make people tap quickly.",
                [
                    "Do not tap the link or download anything from it.",
                    SMS_NEVER_SHARE,
                    SMS_CHECK_OFFICIAL,
                ],
            )
        return sms_result(
            "suspicious_link", "caution", "Contains a link",
            "This message contains a link. This demo cannot tell whether the link is safe or fake.",
            [
                "Avoid tapping the link until you are sure about it.",
                SMS_CHECK_OFFICIAL,
            ],
        )

    # 3) A one-time password message.
    if SMS_OTP_RE.search(text):
        return sms_result(
            "otp_message", "info", "One-time password (OTP) message",
            "This looks like an OTP message. An OTP is a short-lived code used to confirm a login or a payment. "
            "Anyone who has the code can approve that action.",
            [
                "Use the code only in the app or website where you just started that action.",
                "If you did not request it, ignore the code. Someone may be trying to use your account, "
                "so contact your bank through its official app or helpline.",
                SMS_NEVER_SHARE,
            ],
        )

    # 4) DBT, pension, subsidy or scholarship.
    if SMS_DBT_RE.search(text):
        return sms_result(
            "dbt_pension", "info", "Government benefit message (DBT, pension, or subsidy)",
            "This looks like a message about a government benefit such as DBT, pension, subsidy, or PM-Kisan. "
            "Such messages usually say that a payment was made or is being processed. "
            "This demo cannot confirm that any payment really happened.",
            [
                "To check your real payment, use the official scheme portal, your bank's app or passbook, "
                "or your local office.",
                "Be careful if the message asks for money, an OTP, a PIN, or bank details.",
            ],
        )

    # 5) A debit alert.
    if SMS_DEBIT_RE.search(text):
        return sms_result(
            "debit_alert", "info", "Debit alert (money going out)",
            "This looks like a debit alert. It says money was taken out of an account, "
            "and usually shows the amount, the date, and part of the account number. "
            "This demo cannot confirm that the payment really happened.",
            [
                "If you recognise this payment, no action is needed.",
                "If you do not recognise it, contact your bank right away through its official app or helpline.",
                "Check the real transaction in your bank's official app or passbook.",
            ],
        )

    # 6) A credit alert.
    if SMS_CREDIT_RE.search(text):
        return sms_result(
            "credit_alert", "info", "Credit alert (money coming in)",
            "This looks like a credit alert. It says money was added to an account. "
            "This demo cannot confirm that the money really arrived.",
            [
                "Check your balance in your bank's official app or passbook.",
                "Be careful if someone says the money was sent by mistake and asks you to send it back. "
                "Check with your bank first.",
            ],
        )

    # 7) Anything else.
    return sms_result(
        "unknown", "unknown", "Cannot identify this message",
        "This demo could not tell what kind of message this is. "
        "That does not mean it is safe or unsafe.",
        [
            "Do not tap links or call numbers in a message you are unsure about.",
            SMS_NEVER_SHARE,
            SMS_CHECK_OFFICIAL,
        ],
    )
SMS_DISCLAIMER_HI = (
    "यह सिर्फ़ एक डेमो है जो सरल नियमों से काम करता है। यह नहीं बता सकता कि कोई संदेश असली है या नहीं। "
    "पक्का करने के लिए अपने बैंक के आधिकारिक ऐप, हेल्पलाइन या शाखा से जाँच करें।"
)
SMS_NEVER_SHARE_HI = (
    "अपना ओटीपी, पिन, पासवर्ड या कार्ड की जानकारी किसी को न बताएं, चाहे वह खुद को बैंक का कर्मचारी ही क्यों न बताए।"
)
SMS_CHECK_OFFICIAL_HI = (
    "बैंक के आधिकारिक ऐप, कार्ड या पासबुक पर छपे हेल्पलाइन नंबर, या शाखा से जाँच करें। "
    "संदेश में दिए गए नंबर या लिंक का इस्तेमाल न करें।"
)

# Hindi text for each result, keyed by "category:risk".
SMS_HINDI = {
    "secret_request:high": (
        "ओटीपी या पिन माँगने वाला संदेश",
        "ऐसा लगता है कि यह संदेश आपसे ओटीपी, पिन, पासवर्ड या कोई गुप्त कोड माँग रहा है। "
        "असली बैंक और सरकारी दफ़्तर ये चीज़ें एसएमएस या फ़ोन पर नहीं माँगते। यह ठगी का आम तरीका है।",
        [SMS_NEVER_SHARE_HI, "इस संदेश का जवाब न दें।", SMS_CHECK_OFFICIAL_HI],
    ),
    "suspicious_link:high": (
        "जल्दबाज़ी वाला संदेश और लिंक",
        "इस संदेश में लिंक है और जल्दबाज़ी या डराने वाले शब्द हैं, जैसे खाता बंद होना, अपडेट या इनाम। "
        "ठग अक्सर लोगों से जल्दी में लिंक खुलवाने के लिए ऐसा करते हैं।",
        ["लिंक पर न दबाएं और उससे कुछ डाउनलोड न करें।", SMS_NEVER_SHARE_HI, SMS_CHECK_OFFICIAL_HI],
    ),
    "suspicious_link:caution": (
        "संदेश में लिंक है",
        "इस संदेश में एक लिंक है। यह डेमो नहीं बता सकता कि लिंक सुरक्षित है या नकली।",
        ["जब तक पक्का न हो जाए, लिंक पर न दबाएं।", SMS_CHECK_OFFICIAL_HI],
    ),
    "otp_message:info": (
        "ओटीपी वाला संदेश",
        "यह ओटीपी वाला संदेश लगता है। ओटीपी एक छोटे समय का कोड है, जिससे लॉगिन या भुगतान की पुष्टि होती है। "
        "जिसके पास यह कोड होता है, वह वह काम पूरा कर सकता है।",
        [
            "कोड सिर्फ़ उसी ऐप या वेबसाइट में डालें जहाँ आपने खुद वह काम शुरू किया था।",
            "अगर आपने कोड नहीं माँगा था, तो उसे अनदेखा करें और बैंक के आधिकारिक ऐप या हेल्पलाइन से संपर्क करें।",
            SMS_NEVER_SHARE_HI,
        ],
    ),
    "dbt_pension:info": (
        "सरकारी योजना का संदेश",
        "यह पेंशन, डीबीटी, सब्सिडी या पीएम-किसान जैसी सरकारी योजना का संदेश लगता है। "
        "ऐसे संदेश आम तौर पर बताते हैं कि भुगतान हुआ है या प्रक्रिया में है। यह डेमो पक्का नहीं कर सकता कि भुगतान सच में हुआ।",
        [
            "असली भुगतान देखने के लिए योजना का आधिकारिक पोर्टल, बैंक का ऐप या पासबुक, या स्थानीय कार्यालय देखें।",
            "सावधान रहें अगर संदेश पैसे, ओटीपी, पिन या बैंक की जानकारी माँगता है।",
        ],
    ),
    "debit_alert:info": (
        "डेबिट संदेश (पैसे कटे)",
        "यह डेबिट संदेश लगता है। इसका मतलब है कि किसी खाते से पैसे निकले हैं। "
        "इसमें आम तौर पर राशि, तारीख और खाता नंबर का कुछ हिस्सा होता है। यह डेमो पक्का नहीं कर सकता कि भुगतान सच में हुआ।",
        [
            "अगर आप इस भुगतान को पहचानते हैं, तो कुछ करने की ज़रूरत नहीं है।",
            "अगर नहीं पहचानते, तो तुरंत बैंक के आधिकारिक ऐप या हेल्पलाइन से संपर्क करें।",
            "असली लेन-देन बैंक के आधिकारिक ऐप या पासबुक में देखें।",
        ],
    ),
    "credit_alert:info": (
        "क्रेडिट संदेश (पैसे आए)",
        "यह क्रेडिट संदेश लगता है। इसका मतलब है कि किसी खाते में पैसे जुड़े हैं। "
        "यह डेमो पक्का नहीं कर सकता कि पैसे सच में आए।",
        [
            "अपना बैलेंस बैंक के आधिकारिक ऐप या पासबुक में देखें।",
            "अगर कोई कहे कि पैसे गलती से भेज दिए और वापस माँगे, तो पहले अपने बैंक से पूछें।",
        ],
    ),
    "unknown:unknown": (
        "इस संदेश को पहचान नहीं पाया",
        "यह डेमो समझ नहीं पाया कि यह किस तरह का संदेश है। इसका मतलब यह नहीं कि संदेश सुरक्षित या असुरक्षित है।",
        [
            "जिस संदेश पर भरोसा न हो, उसके लिंक या नंबर का इस्तेमाल न करें।",
            SMS_NEVER_SHARE_HI,
            SMS_CHECK_OFFICIAL_HI,
        ],
    ),
}


def localize_sms_hindi(reply: SmsReply) -> SmsReply:
    """Swap in the Hindi text for this result. Unknown combinations stay in English."""
    entry = SMS_HINDI.get(f"{reply.category}:{reply.risk}")
    if entry is None:
        return reply
    title, explanation, advice = entry
    return SmsReply(
        category=reply.category,
        risk=reply.risk,
        title=title,
        explanation=explanation,
        advice=advice,
        disclaimer=SMS_DISCLAIMER_HI,
    )


def build_spoken_text(reply: SmsReply) -> str:
    """A short version to read aloud: title, explanation, first tip, disclaimer."""
    parts = [reply.title + "।" if reply.reply_language == "hi" else reply.title + ".", reply.explanation]
    if reply.advice:
        parts.append(reply.advice[0])
    parts.append(reply.disclaimer)
    return " ".join(parts)

@app.post("/api/sms/explain", response_model=SmsReply)
def explain_sms_message(payload: SmsRequest) -> SmsReply:
    """Explain a pasted SMS in plain language. Nothing is stored, logged, or sent anywhere."""
    lang = "hi" if payload.lang == "hi" else "en"
    reply = explain_sms(payload.text)
    if lang == "hi":
        reply = localize_sms_hindi(reply)
    reply.reply_language = lang
    reply.spoken_text = build_spoken_text(reply)
    return reply
# ---------------------------------------------------------------------------
# Starting flows, and asking a short question when the request is unclear.
# ---------------------------------------------------------------------------

CLARIFY_COMPLAINT_WORDS = {"deducted", "debited", "debit", "kat", "kata", "kate", "कट", "कटे"}
CLARIFY_BENEFIT_WORDS = {"status", "स्थिति"}


def start_complaint_reply(sid: str, hindi: bool) -> VoiceReply:
    start_session(sid)
    return flow_reply(
        sid, "awaiting_description", hindi,
        "यह सिर्फ़ एक डेमो है, कोई असली शिकायत दर्ज नहीं होगी। कृपया बताइए, भुगतान के साथ क्या हुआ? "
        "अकाउंट नंबर, पिन, पासवर्ड या ओटीपी न बोलें।",
        "This is only a demo, and no real complaint will be filed. Please tell me what happened with your payment. "
        "Do not say account numbers, PINs, passwords, or OTPs.",
    )


def start_benefit_reply(sid: str, hindi: bool) -> VoiceReply:
    start_benefit_session(sid)
    return benefit_reply(
        sid, "awaiting_example_choice", hindi,
        "मैं सिर्फ़ एक डेमो हूँ, इसलिए आपके असली पेंशन, डीबीटी या सब्सिडी भुगतान रिकॉर्ड नहीं देख सकता। "
        "मैं आपसे आधार, अकाउंट नंबर, पिन, पासवर्ड या ओटीपी नहीं माँगूँगा। "
        "क्या आप जानना चाहेंगे कि भुगतान की स्थिति कैसी दिख सकती है, एक काल्पनिक उदाहरण के साथ? 'हाँ' या 'नहीं' बोलें।",
        "I am only a demo, so I cannot see your real pension, DBT, or subsidy payment records. "
        "I will never ask for your Aadhaar number, account number, PIN, password, or OTP. "
        "Would you like to hear a fictional example of how a payment status might look? Say 'yes' or 'no'.",
    )


def sms_help_reply(sid: str, hindi: bool) -> VoiceReply:
    # Temporary: the SMS tools move into the conversation in Stage 3.
    return VoiceReply(
        intent="sms_help",
        response=(
            "मैं संदेश समझाने में मदद कर सकता हूँ। यह सिर्फ़ एक डेमो है और यह नहीं बता सकता कि संदेश असली है या नहीं। "
            "कृपया इस पेज पर नीचे वाले डिब्बे में संदेश चिपकाइए। चिपकाने से पहले ओटीपी या खाते के अंकों की जगह X लिख दें।"
            if hindi else
            "I can help you understand a message. This is only a demo, and it cannot tell whether a message is genuine. "
            "Please paste the message in the box lower on this page. Before pasting, replace any OTP or account digits with X."
        ),
        session_id=sid,
        flow_step="sms_help",
    )


def clarify_reply(sid: str, step: str, hindi: bool, hi: str, en: str) -> VoiceReply:
    return VoiceReply(
        intent="clarify",
        response=hi if hindi else en,
        session_id=sid,
        flow_step=step,
    )


def start_clarify_reply(sid: str, hindi: bool) -> VoiceReply:
    if len(SESSIONS) >= MAX_SESSIONS:
        SESSIONS.pop(next(iter(SESSIONS)))  # drop the oldest one
    SESSIONS[sid] = {"flow": "clarify", "step": "awaiting_topic"}
    return clarify_reply(
        sid, "clarify", hindi,
        "मैं ठीक से समझ नहीं पाया। क्या आपका भुगतान फेल हुआ है, क्या आप पेंशन या डीबीटी भुगतान की स्थिति जानना चाहते हैं, "
        "या आपको किसी संदेश को समझना है?",
        "I want to be sure I understand. Did a payment fail, do you want to check a pension or DBT payment, "
        "or do you want help understanding a message?",
    )


def run_clarify_step(sid: str, state: dict, text: str, hindi: bool) -> VoiceReply:
    words = split_into_words(text)

    if words & CANCEL_WORDS:
        SESSIONS.pop(sid, None)
        return clarify_reply(
            sid, "ended", hindi,
            "ठीक है, कोई बात नहीं। कुछ भी सहेजा नहीं गया है।",
            "Okay, no problem. Nothing was saved.",
        )

    # Never keep anything that looks like Aadhaar, OTP, PIN, password or a long number.
    if BENEFIT_SENSITIVE_RE.search(text):
        return clarify_reply(
            sid, "clarify", hindi,
            "कृपया आधार, अकाउंट नंबर, पिन, पासवर्ड या ओटीपी न बोलें। मैंने इसे सहेजा नहीं है। "
            "बताइए: भुगतान फेल हुआ, पेंशन की स्थिति, या कोई संदेश?",
            "Please do not say Aadhaar, account numbers, PINs, passwords, or OTPs. I did not save that. "
            "Tell me: a failed payment, a pension status, or a message?",
        )

    if words & SMS_WORDS:
        SESSIONS.pop(sid, None)
        return sms_help_reply(sid, hindi)

    if looks_like_failed_payment(text) or words & CLARIFY_COMPLAINT_WORDS:
        return start_complaint_reply(sid, hindi)  # replaces the clarify session

    if words & BENEFIT_WORDS or words & CLARIFY_BENEFIT_WORDS:
        return start_benefit_reply(sid, hindi)  # replaces the clarify session

    if words & NO_WORDS:
        SESSIONS.pop(sid, None)
        return clarify_reply(
            sid, "ended", hindi,
            "ठीक है, कोई बात नहीं। कुछ भी सहेजा नहीं गया है।",
            "Okay, no problem. Nothing was saved.",
        )

    return clarify_reply(
        sid, "clarify", hindi,
        "कृपया बताइए: भुगतान फेल हुआ, पेंशन या डीबीटी की स्थिति, या कोई संदेश समझना है?",
        "Please tell me: a failed payment, a pension or DBT status, or help with a message?",
    )

@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "mock-demo"}


@app.post("/api/voice/respond", response_model=VoiceReply)
def respond(payload: VoiceRequest) -> VoiceReply:
    """Detect the language from the text, then build the reply. No bank systems are contacted."""
    sid = payload.session_id or uuid.uuid4().hex
    state = SESSIONS.get(sid)
    previous = state.get("lang") if state else None
    lang = detect_language(payload.text, previous)

    reply = build_reply(payload, lang == "hi", sid)

    if sid in SESSIONS:
        SESSIONS[sid]["lang"] = lang  # remember the language for short answers like "yes"
    reply.reply_language = lang
    return reply


def build_reply(payload: VoiceRequest, hindi: bool, sid: str) -> VoiceReply:
    """Choose the right flow and write the reply (the old body of respond)."""
    text = payload.text.lower()

    # 1) Already in a flow? Continue it.
    state = SESSIONS.get(sid)
    if state is not None:
        if state.get("flow") == "benefit":
            return run_benefit_step(sid, state, payload.text, hindi)
        if state.get("flow") == "clarify":
            return run_clarify_step(sid, state, payload.text, hindi)
        return run_complaint_step(sid, state, payload.text, hindi)

    # 2) Not in a flow yet: decide by meaning which flow fits.
    complaint = looks_like_failed_payment(payload.text)
    benefit = looks_like_benefit_status(payload.text)
    route = route_request(payload.text, complaint, benefit)

    if route == "complaint":
        return start_complaint_reply(sid, hindi)
    if route == "benefit":
        return start_benefit_reply(sid, hindi)
    if route == "sms":
        return sms_help_reply(sid, hindi)
    if route == "clarify":
        return start_clarify_reply(sid, hindi)
    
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
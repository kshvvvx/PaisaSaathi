from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(title="PaisaSaathi Demo API", version="0.1.0")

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


class VoiceReply(BaseModel):
    intent: str
    response: str
    demo: bool = True


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "mock-demo"}


@app.post("/api/voice/respond", response_model=VoiceReply)
def respond(payload: VoiceRequest) -> VoiceReply:
    """Return a safe, deterministic demo reply. No bank systems are contacted."""
    text = payload.text.lower()
    hindi = payload.language.lower().startswith("hi")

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

    return VoiceReply(intent=intent, response=response)

import pytest
from fastapi.testclient import TestClient

from app.main import SESSIONS, app

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_sessions():
    """Start every test with no saved conversations."""
    SESSIONS.clear()
    yield
    SESSIONS.clear()


def say(text: str, sid: str, language: str = "en-IN") -> dict:
    """Send one spoken sentence to the backend and return the JSON reply."""
    result = client.post(
        "/api/voice/respond",
        json={"text": text, "language": language, "session_id": sid},
    )
    assert result.status_code == 200
    return result.json()


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

def test_health():
    result = client.get("/api/health")
    assert result.status_code == 200
    assert result.json()["mode"] == "mock-demo"


# ---------------------------------------------------------------------------
# Failed-payment complaint flow
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "Mere paise kat gaye lekin saamne wale ko nahi mile",
    "Paisa debit ho gaya but payment nahi pahuncha",
    "UPI payment failed",
    "Money was deducted but the recipient didn't get it",
    "I sent the payment but it hasn't arrived",
    "पैसे कट गए लेकिन दुकानदार को नहीं मिले",
])
def test_failed_payment_phrases_start_complaint(text):
    data = say(text, "s1")
    assert data["intent"] == "failed_payment_flow"
    assert data["flow_step"] == "awaiting_description"


@pytest.mark.parametrize("text, intent", [
    ("What is my balance?", "balance_question"),
    ("Hello", "general_help"),
])
def test_unrelated_requests_do_not_start_complaint(text, intent):
    data = say(text, "s1")
    assert data["intent"] == intent
    assert data["flow_step"] is None


def test_full_complaint_flow_gives_sample_reference():
    data = say("my payment failed", "c1")
    assert data["flow_step"] == "awaiting_description"

    data = say("money was deducted but shop got nothing", "c1")
    assert data["flow_step"] == "awaiting_day"

    data = say("yesterday", "c1")
    assert data["flow_step"] == "awaiting_confirm"

    data = say("confirm", "c1")
    assert data["flow_step"] == "done"
    assert data["sample_reference"].startswith("DEMO-")
    assert "SAMPLE" in data["response"]
    assert "c1" not in SESSIONS  # the temporary session is cleaned up


def test_complaint_cancel():
    say("my payment failed", "c2")
    data = say("cancel", "c2")
    assert data["flow_step"] == "cancelled"
    assert data["sample_reference"] is None
    assert "c2" not in SESSIONS


def test_no_at_confirm_step_cancels():
    say("my payment failed", "c3")
    say("money was deducted", "c3")
    say("yesterday", "c3")
    data = say("no", "c3")
    assert data["flow_step"] == "cancelled"
    assert data["sample_reference"] is None


def test_complaint_refuses_and_does_not_save_sensitive_details():
    say("my payment failed", "c4")

    data = say("my OTP is 123456", "c4")
    assert data["flow_step"] == "awaiting_description"  # did not move forward
    assert "did not save" in data["response"]
    assert SESSIONS["c4"]["description"] == ""

    say("money was deducted", "c4")
    data = say("my pin is 1234", "c4")
    assert data["flow_step"] == "awaiting_day"  # still waiting for the day
    assert SESSIONS["c4"]["day"] == ""


# ---------------------------------------------------------------------------
# Pension / DBT / subsidy status conversation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "What is my pension status?",
    "DBT payment kab aaya?",
    "PM-Kisan payment status",
])
def test_benefit_phrases_start_conversation(text):
    data = say(text, "b1")
    assert data["intent"] == "benefit_status_flow"
    assert data["flow_step"] == "awaiting_example_choice"
    assert "cannot see" in data["response"] or "नहीं देख सकता" in data["response"]
    assert "FICTIONAL" not in data["response"]  # no example before the user agrees


def test_benefit_example_shown_only_after_yes():
    say("What is my pension status?", "b2")
    data = say("yes", "b2")
    assert data["flow_step"] == "example_shown"
    assert "FICTIONAL" in data["response"]
    assert "not your actual payment" in data["response"]
    assert "b2" not in SESSIONS


def test_benefit_no_ends_politely_without_example():
    say("PM-Kisan payment status", "b3")
    data = say("no", "b3")
    assert data["flow_step"] == "ended"
    assert "FICTIONAL" not in data["response"]
    assert "b3" not in SESSIONS


def test_benefit_unclear_answer_asks_again():
    say("DBT payment kab aaya", "b4")
    data = say("maybe", "b4")
    assert data["flow_step"] == "awaiting_example_choice"
    assert "FICTIONAL" not in data["response"]
    assert "b4" in SESSIONS  # still waiting for yes or no


def test_benefit_refuses_aadhaar_and_does_not_continue():
    say("pension status", "b5")
    data = say("my Aadhaar is 123412341234", "b5")
    assert data["flow_step"] == "awaiting_example_choice"
    assert "did not save" in data["response"]
    assert "FICTIONAL" not in data["response"]


def test_benefit_cancel_ends_conversation():
    say("pension status", "b6")
    data = say("cancel", "b6")
    assert data["flow_step"] == "ended"
    assert "b6" not in SESSIONS


def test_hindi_benefit_flow():
    data = say("मेरी पेंशन कब आएगी", "b7", language="hi-IN")
    assert data["flow_step"] == "awaiting_example_choice"
    assert "काल्पनिक" in data["response"]

    data = say("हाँ", "b7", language="hi-IN")
    assert data["flow_step"] == "example_shown"
    assert "काल्पनिक" in data["response"]


def test_failed_pension_payment_starts_complaint_not_benefit_flow():
    data = say("PM-Kisan payment failed", "m1")
    assert data["intent"] == "failed_payment_flow"
    assert data["flow_step"] == "awaiting_description"


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------

def test_two_sessions_do_not_mix():
    say("my payment failed", "x1")
    say("pension status", "x2")
    assert SESSIONS["x1"]["step"] == "awaiting_description"
    assert SESSIONS["x2"]["step"] == "awaiting_example_choice"
    assert SESSIONS["x2"]["flow"] == "benefit"
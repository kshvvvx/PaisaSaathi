import pytest
from fastapi.testclient import TestClient

from app.main import SESSIONS, app, looks_like_benefit_status, looks_like_failed_payment
from app.router import route_request

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_sessions():
    SESSIONS.clear()
    yield
    SESSIONS.clear()


def say(text: str, sid: str) -> dict:
    result = client.post(
        "/api/voice/respond",
        json={"text": text, "language": "en-IN", "session_id": sid},
    )
    assert result.status_code == 200
    return result.json()


# ---------------------------------------------------------------------------
# The router on its own
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("my payment problem", "clarify"),
    ("pension payment problem", "clarify"),
    ("I got a message about my pension", "sms"),
    ("a message that my payment failed", "clarify"),
    ("PM-Kisan payment failed", "complaint"),
    ("DBT payment kab aaya", "benefit"),
    ("What is my balance?", "none"),
    ("Hello", "none"),
])
def test_route_request(text, expected):
    route = route_request(text, looks_like_failed_payment(text), looks_like_benefit_status(text))
    assert route == expected


# ---------------------------------------------------------------------------
# Follow-up questions through the API
# ---------------------------------------------------------------------------

def test_vague_request_asks_a_question():
    data = say("my payment problem", "r1")
    assert data["intent"] == "clarify"
    assert data["flow_step"] == "clarify"
    assert "r1" in SESSIONS


def test_answer_failed_payment_starts_complaint():
    say("my payment problem", "r2")
    data = say("payment failed", "r2")
    assert data["intent"] == "failed_payment_flow"
    assert data["flow_step"] == "awaiting_description"


def test_answer_pension_starts_benefit_flow():
    say("pension issue", "r3")
    data = say("pension status", "r3")
    assert data["intent"] == "benefit_status_flow"
    assert data["flow_step"] == "awaiting_example_choice"


def test_answer_message_points_to_sms_tools():
    say("my payment problem", "r4")
    data = say("a message", "r4")
    assert data["intent"] == "sms_help"
    assert "r4" not in SESSIONS


def test_cancel_during_question_ends_it():
    say("my payment problem", "r5")
    data = say("cancel", "r5")
    assert data["flow_step"] == "ended"
    assert "r5" not in SESSIONS


def test_no_during_question_ends_it():
    say("my payment problem", "r6")
    data = say("no", "r6")
    assert data["flow_step"] == "ended"
    assert "r6" not in SESSIONS


def test_unclear_answer_asks_again():
    say("my payment problem", "r7")
    data = say("banana", "r7")
    assert data["intent"] == "clarify"
    assert data["flow_step"] == "clarify"
    assert "r7" in SESSIONS


def test_secret_in_answer_is_refused():
    say("my payment problem", "r8")
    data = say("my OTP is 123456", "r8")
    assert data["intent"] == "clarify"
    assert "did not save" in data["response"]
    assert "r8" in SESSIONS


def test_message_about_pension_goes_straight_to_sms_help():
    data = say("I got a message about my pension", "r9")
    assert data["intent"] == "sms_help"


def test_hindi_vague_request_gets_hindi_question():
    data = say("मेरी पेंशन में दिक्कत है", "r10")
    assert data["intent"] == "clarify"
    assert data["reply_language"] == "hi"


def test_clear_requests_still_work():
    assert say("PM-Kisan payment failed", "r11")["intent"] == "failed_payment_flow"
    data = say("What is my balance?", "r12")
    assert data["intent"] == "balance_question"
    assert data["flow_step"] is None


def test_inside_a_flow_new_topic_is_taken_as_an_answer():
    say("my payment failed", "r13")
    data = say("actually check my pension", "r13")
    assert data["intent"] == "failed_payment_flow"
    assert data["flow_step"] == "awaiting_day"
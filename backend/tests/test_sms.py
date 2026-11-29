import pytest
from fastapi.testclient import TestClient

from app.main import SESSIONS, app

client = TestClient(app)


def explain(text: str) -> dict:
    """Send one pasted SMS to the backend and return the JSON reply."""
    result = client.post("/api/sms/explain", json={"text": text})
    assert result.status_code == 200
    return result.json()


# ---------------------------------------------------------------------------
# The example messages, one for each kind of result
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, category, risk", [
    ("Your OTP is 482913. Do not share it with anyone. -BANK", "otp_message", "info"),
    ("Dear customer, share your OTP to avoid account block", "secret_request", "high"),
    ("Your account is blocked. Update KYC now at http://sbi-kyc-update.xyz", "suspicious_link", "high"),
    ("Track your parcel at www.example.com", "suspicious_link", "caution"),
    ("Rs 2,500 debited from A/c XX1234 on 12-Nov. Avl bal Rs 10,000", "debit_alert", "info"),
    ("Rs 1,500 credited to your account", "credit_alert", "info"),
    ("PM-Kisan installment of Rs 2000 credited to your account", "dbt_pension", "info"),
    ("पैसे आपके खाते में जमा हुए", "credit_alert", "info"),
    ("Hi, see you at lunch tomorrow", "unknown", "unknown"),
])
def test_example_messages(text, category, risk):
    data = explain(text)
    assert data["category"] == category
    assert data["risk"] == risk
    assert data["demo"] is True
    assert "cannot verify" in data["disclaimer"]  # every result says it cannot verify
    assert len(data["advice"]) >= 1


# ---------------------------------------------------------------------------
# The OTP loophole: a warning in one sentence must not hide a request in another
# ---------------------------------------------------------------------------

def test_request_after_a_warning_is_still_high_risk():
    data = explain("Never share your OTP with anyone. To unblock your account, reply with your OTP now.")
    assert data["category"] == "secret_request"
    assert data["risk"] == "high"


def test_genuine_warning_is_not_treated_as_a_request():
    data = explain("Your OTP is XXXXXX. Never share your OTP with anyone.")
    assert data["category"] == "otp_message"
    assert data["risk"] == "info"


# ---------------------------------------------------------------------------
# Hindi messages
# ---------------------------------------------------------------------------

def test_hindi_request_for_otp_is_high_risk():
    data = explain("अपना ओटीपी तुरंत बताइए")
    assert data["category"] == "secret_request"
    assert data["risk"] == "high"


def test_hindi_warning_is_not_treated_as_a_request():
    data = explain("ओटीपी किसी को न बताएं")
    assert data["category"] == "otp_message"
    assert data["risk"] == "info"


# ---------------------------------------------------------------------------
# Other rules
# ---------------------------------------------------------------------------

def test_shortened_link_with_pushy_words_is_high_risk():
    data = explain("Click bit.ly/abc to claim your reward")
    assert data["category"] == "suspicious_link"
    assert data["risk"] == "high"


def test_pin_inside_another_word_is_not_a_secret_request():
    data = explain("Your shipping parcel will arrive tomorrow")
    assert data["category"] == "unknown"


@pytest.mark.parametrize("text", [
    "Dear customer, share your OTP to avoid account block",
    "Your account is blocked. Update KYC now at http://sbi-kyc-update.xyz",
    "Track your parcel at www.example.com",
    "Hi, see you at lunch tomorrow",
])
def test_risky_and_unclear_messages_point_to_official_channels(text):
    data = explain(text)
    assert "official" in " ".join(data["advice"]).lower()


# ---------------------------------------------------------------------------
# Privacy and input checks
# ---------------------------------------------------------------------------

def test_reply_does_not_repeat_the_pasted_digits():
    data = explain("Your OTP is 482913. Do not share it with anyone.")
    assert "482913" not in str(data)


def test_sms_explainer_does_not_create_saved_sessions():
    SESSIONS.clear()
    explain("Rs 2,500 debited from A/c XX1234")
    assert SESSIONS == {}


def test_empty_message_is_rejected():
    result = client.post("/api/sms/explain", json={"text": ""})
    assert result.status_code == 422


def test_too_long_message_is_rejected():
    result = client.post("/api/sms/explain", json={"text": "a" * 1001})
    assert result.status_code == 422
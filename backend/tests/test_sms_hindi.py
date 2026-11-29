import pytest
from fastapi.testclient import TestClient

from app.main import SESSIONS, SMS_DISCLAIMER_HI, SMS_HINDI, app

client = TestClient(app)


def explain(text: str, lang: str | None = None) -> dict:
    body = {"text": text}
    if lang is not None:
        body["lang"] = lang
    result = client.post("/api/sms/explain", json=body)
    assert result.status_code == 200
    return result.json()


# One message for each kind of result that has Hindi text.
@pytest.mark.parametrize("text, key", [
    ("Dear customer, share your OTP to avoid account block", "secret_request:high"),
    ("Your account is blocked. Update KYC now at http://sbi-kyc-update.xyz", "suspicious_link:high"),
    ("Track your parcel at www.example.com", "suspicious_link:caution"),
    ("Your OTP is XXXXXX. Do not share it with anyone.", "otp_message:info"),
    ("PM-Kisan installment of Rs 2000 credited to your account", "dbt_pension:info"),
    ("Rs 2,500 debited from A/c XX1234 on 12-Nov", "debit_alert:info"),
    ("Rs 1,500 credited to your account", "credit_alert:info"),
    ("Hi, see you at lunch tomorrow", "unknown:unknown"),
])
def test_hindi_result(text, key):
    assert key in SMS_HINDI  # this kind of result has Hindi text
    data = explain(text, "hi")
    assert f"{data['category']}:{data['risk']}" == key  # same detection as English
    assert data["reply_language"] == "hi"
    assert not data["title"].isascii()  # the title is really in Hindi
    assert data["disclaimer"] == SMS_DISCLAIMER_HI
    assert len(data["advice"]) >= 1
    assert data["demo"] is True


def test_english_is_the_default():
    data = explain("Rs 1,500 credited to your account")
    assert data["reply_language"] == "en"
    assert "cannot verify" in data["disclaimer"]


def test_unknown_language_falls_back_to_english():
    data = explain("Rs 1,500 credited to your account", "fr")
    assert data["reply_language"] == "en"
    assert data["title"].isascii()


@pytest.mark.parametrize("lang", ["en", "hi"])
def test_spoken_text_has_tip_and_disclaimer(lang):
    data = explain("Rs 2,500 debited from A/c XX1234", lang)
    assert data["spoken_text"]
    assert data["advice"][0] in data["spoken_text"]
    assert data["disclaimer"] in data["spoken_text"]


def test_hindi_reply_does_not_repeat_pasted_digits():
    data = explain("Your OTP is 482913. Do not share it with anyone.", "hi")
    assert "482913" not in str(data)


def test_hindi_reply_still_catches_a_request_hidden_behind_a_warning():
    data = explain(
        "Never share your OTP with anyone. To unblock your account, reply with your OTP now.", "hi"
    )
    assert data["category"] == "secret_request"
    assert data["risk"] == "high"


def test_hindi_sms_creates_no_saved_sessions():
    SESSIONS.clear()
    explain("Rs 2,500 debited from A/c XX1234", "hi")
    assert SESSIONS == {}
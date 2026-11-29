import re

# The person is talking about a message / SMS.
SMS_WORDS = {"sms", "message", "messages", "msg", "मैसेज", "मेसेज", "संदेश"}

# Vague trouble words. They do not say what kind of problem it is.
PROBLEM_WORDS = {
    "problem", "issue", "trouble", "dikkat", "pareshani", "samasya", "mushkil",
    "दिक्कत", "परेशानी", "समस्या", "मुश्किल",
}

# Money and benefit words (English, Hinglish, Hindi).
MONEY_WORDS = {
    "payment", "paise", "paisa", "money", "upi", "transaction", "pension", "dbt",
    "subsidy", "kisan", "scholarship",
    "पैसे", "पैसा", "पेमेंट", "भुगतान", "यूपीआई", "पेंशन", "डीबीटी", "सब्सिडी", "किसान",
}


def _words(text: str) -> set[str]:
    text = text.lower().replace("'", "").replace("\u2019", "")
    for ch in ".,!?;:\u0964\"()-/":
        text = text.replace(ch, " ")
    return set(text.split())


def route_request(text: str, complaint: bool, benefit: bool) -> str:
    """Decide which flow fits. Returns "complaint", "benefit", "sms", "clarify" or "none".

    `complaint` and `benefit` are the results of the existing checks in main.py.
    """
    words = _words(text)
    sms = bool(words & SMS_WORDS)
    problem = bool(words & PROBLEM_WORDS)
    money = bool(words & MONEY_WORDS)

    if sms:
        # A message plus a payment or pension topic could mean two things, so ask.
        return "clarify" if (complaint or benefit) else "sms"
    if complaint:
        return "complaint"  # clear failed payment wins, even with a pension word
    if benefit:
        return "clarify" if problem else "benefit"
    if money and problem:
        return "clarify"
    return "none"
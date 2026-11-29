import re

# Any letter from the Devanagari block (Hindi script).
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

# Roman-letter words that are clearly Hindi. Words that are also normal
# English or shared by both languages (like "upi" or "pension") are left out.
HINDI_MARKER_WORDS = {
    "mera", "meri", "mere", "mujhe", "mujhko", "hamara", "hamari", "apna", "apni",
    "kab", "kya", "kaise", "kyun", "kyon", "kahan", "kitna", "kitne",
    "nahi", "nahin", "nhi", "haan", "han", "hai", "hain", "tha", "thi",
    "gaya", "gaye", "gayi", "hua", "hui", "hue", "kat", "kata", "kate",
    "aaya", "aayi", "aaye", "aaegi", "aayega", "aayegi", "mila", "mile", "mili",
    "paise", "paisa", "lekin", "aur", "bhi", "abhi", "wale", "wala", "wali",
    "karna", "karni", "karo", "kijiye", "batao", "bataiye", "dikhao", "dikhaiye",
    "chahiye", "chahta", "chahti", "madad", "kripya", "shikayat", "sahi", "bhejo",
    "pahuncha", "pahunche", "pahunchi", "kal", "aaj", "parso",
}

# Short answers that belong to no language, so the conversation keeps its language.
NEUTRAL_WORDS = {
    "yes", "no", "ok", "okay", "cancel", "confirm", "stop", "sure", "yeah", "yep",
    "maybe", "hello", "hi", "thanks",
}


def detect_language(text: str, previous: str | None = None) -> str:
    """Return "hi" (Hindi or Hinglish) or "en" (English).

    `previous` is the language of the conversation so far. It is used only when the
    text is a short answer such as "yes" that does not show a language by itself.
    """
    if DEVANAGARI_RE.search(text):
        return "hi"

    cleaned = text.lower().replace("'", "").replace("\u2019", "")
    words = re.findall(r"[a-z]+", cleaned)

    if any(word in HINDI_MARKER_WORDS for word in words):
        return "hi"

    if words and all(word in NEUTRAL_WORDS for word in words):
        return previous or "en"

    return "en"
"""
Rule-based heuristics to catch obvious scam/fake-news signals.
Used alongside the ML classifier — rules can override/boost confidence.
"""
import re

URGENCY_WORDS = [
    "urgent", "immediately", "within 24 hours", "act now", "limited time",
    "expire", "expires today", "last chance", "hurry", "right now", "within 2 hours"
]

MONEY_BAIT_WORDS = [
    "won", "winner", "lottery", "prize", "claim now", "free recharge",
    "double your money", "guaranteed return", "cashback", "lucky draw"
]

CREDENTIAL_REQUEST_WORDS = [
    "otp", "share your otp", "aadhar", "bank details", "cvv", "pin number",
    "kyc", "verify your account", "update your details", "password"
]

FAKE_NEWS_TRIGGER_WORDS = [
    "forward this", "share before", "share immediately", "leaked", "government hiding",
    "doctors are hiding", "secret cure", "they don't want you to know"
]

URL_PATTERN = re.compile(r"(https?://|www\.)[^\s]+", re.IGNORECASE)
SHORTENER_DOMAINS = ["bit.ly", "tinyurl", "t.co", "goo.gl", "is.gd", "rebrand.ly"]


def extract_urls(text: str):
    return URL_PATTERN.findall(text)


def has_shortened_url(text: str) -> bool:
    return any(domain in text.lower() for domain in SHORTENER_DOMAINS)


def keyword_hits(text: str, keywords: list) -> list:
    text_lower = text.lower()
    return [kw for kw in keywords if kw in text_lower]


def rule_based_signals(text: str) -> dict:
    """Returns a dict of triggered signals + a heuristic risk score (0-1)."""
    urgency = keyword_hits(text, URGENCY_WORDS)
    money_bait = keyword_hits(text, MONEY_BAIT_WORDS)
    credential_request = keyword_hits(text, CREDENTIAL_REQUEST_WORDS)
    fake_news_triggers = keyword_hits(text, FAKE_NEWS_TRIGGER_WORDS)
    shortened_url = has_shortened_url(text)
    urls = extract_urls(text)

    score = 0.0
    score += 0.2 if urgency else 0
    score += 0.25 if money_bait else 0
    score += 0.3 if credential_request else 0
    score += 0.15 if fake_news_triggers else 0
    score += 0.2 if shortened_url else 0
    score = min(score, 1.0)

    return {
        "urgency_words": urgency,
        "money_bait_words": money_bait,
        "credential_request_words": credential_request,
        "fake_news_trigger_words": fake_news_triggers,
        "has_shortened_url": shortened_url,
        "urls_found": urls,
        "heuristic_risk_score": round(score, 2),
    }

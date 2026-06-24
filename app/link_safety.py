"""
Checks URLs found in a message against Google's Safe Browsing API to detect
known phishing/malware sites. Requires a free API key:
https://developers.google.com/safe-browsing/v4/get-started

Add to .env:
    GOOGLE_SAFE_BROWSING_API_KEY=your_key_here

If no key is set, this module safely no-ops (returns "unknown" for every URL)
so the rest of the app keeps working without it.
"""
import os
import requests

SAFE_BROWSING_URL = "https://safebrowsing.googleapis.com/v4/threatMatches:find"

THREAT_TYPES = [
    "MALWARE",
    "SOCIAL_ENGINEERING",  # covers phishing
    "UNWANTED_SOFTWARE",
    "POTENTIALLY_HARMFUL_APPLICATION",
]


def check_urls(urls: list) -> dict:
    """
    Returns: {
        "checked": bool,           # whether a real API check happened
        "unsafe_urls": [...],      # URLs flagged as malicious
        "details": {...},          # raw threat info per URL, if any
    }
    """
    if not urls:
        return {"checked": False, "unsafe_urls": [], "details": {}}

    api_key = os.getenv("GOOGLE_SAFE_BROWSING_API_KEY", "").strip()
    if not api_key:
        # No API key configured — skip silently, don't break the app
        return {"checked": False, "unsafe_urls": [], "details": {}}

    body = {
        "client": {"clientId": "ai-scam-detector", "clientVersion": "1.0.0"},
        "threatInfo": {
            "threatTypes": THREAT_TYPES,
            "platformTypes": ["ANY_PLATFORM"],
            "threatEntryTypes": ["URL"],
            "threatEntries": [{"url": url} for url in urls],
        },
    }

    try:
        resp = requests.post(
            SAFE_BROWSING_URL,
            params={"key": api_key},
            json=body,
            timeout=5,
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException:
        # Network/API failure — fail safe, don't block the whole verdict
        return {"checked": False, "unsafe_urls": [], "details": {}}

    matches = data.get("matches", [])
    unsafe_urls = list({m["threat"]["url"] for m in matches})
    details = {m["threat"]["url"]: m.get("threatType") for m in matches}

    return {"checked": True, "unsafe_urls": unsafe_urls, "details": details}

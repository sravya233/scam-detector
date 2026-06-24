"""
Main FastAPI application.

Endpoints:
- POST /api/check        -> programmatic check (JSON in, JSON out), for testing/integration
- POST /whatsapp/webhook -> Twilio WhatsApp webhook (receives forwarded messages, replies with verdict)
- POST /api/feedback     -> store user feedback on a verdict
- GET  /health           -> health check

Run locally:
    uvicorn app.main:app --reload --port 8000
"""
import os
from dotenv import load_dotenv

load_dotenv()  # must run before importing app modules that read env vars at import time

from fastapi import FastAPI, Request, Form
from fastapi.responses import PlainTextResponse, JSONResponse
from twilio.twiml.messaging_response import MessagingResponse

from app.classifier import classify_message
from app.database import (
    log_message,
    save_user_feedback,
    get_last_message_for_sender,
    mark_feedback_given,
)

app = FastAPI(title="AI Scam & Fake News Detector")

DB_ENABLED = os.getenv("DB_ENABLED", "true").lower() == "true"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/check")
async def api_check(request: Request):
    """
    Programmatic check endpoint.
    Body: {"text": "message to analyze", "sender": "optional_id"}
    """
    body = await request.json()
    text = body.get("text", "").strip()
    sender = body.get("sender", "api_user")

    if not text:
        return JSONResponse({"error": "text field is required"}, status_code=400)

    verdict = classify_message(text)

    message_id = None
    if DB_ENABLED:
        try:
            message_id = log_message(sender, text, verdict)
        except Exception as e:
            verdict["db_warning"] = f"Could not log to DB: {e}"

    verdict["message_id"] = message_id
    return JSONResponse(verdict)


@app.post("/api/feedback")
async def api_feedback(request: Request):
    """
    Body: {"message_id": "...", "sender": "...", "was_correct": true/false, "correct_label": "scam"}
    """
    body = await request.json()
    save_user_feedback(
        message_id=body.get("message_id"),
        sender=body.get("sender", "unknown"),
        was_correct=body.get("was_correct", True),
        correct_label=body.get("correct_label"),
    )
    return {"status": "feedback recorded"}


@app.post("/whatsapp/webhook")
async def whatsapp_webhook(
    Body: str = Form(...),
    From: str = Form(...),
):
    """
    Twilio WhatsApp webhook. Configure this URL in your Twilio WhatsApp Sandbox
    or WhatsApp Business sender settings as the 'When a message comes in' webhook.
    """
    text = Body.strip()
    sender = From  # e.g. "whatsapp:+91XXXXXXXXXX"

    feedback_reply = handle_feedback_reply(text, sender)
    if feedback_reply is not None:
        twiml = MessagingResponse()
        twiml.message(feedback_reply)
        return PlainTextResponse(content=str(twiml), media_type="application/xml")

    verdict = classify_message(text)

    message_id = None
    if DB_ENABLED:
        try:
            message_id = log_message(sender, text, verdict)
        except Exception:
            message_id = None

    reply_text = format_whatsapp_reply(verdict)

    twiml = MessagingResponse()
    twiml.message(reply_text)
    return PlainTextResponse(content=str(twiml), media_type="application/xml")


def handle_feedback_reply(text: str, sender: str):
    """
    Detects CORRECT / WRONG (optionally with a corrected label, e.g.
    'WRONG legit' or 'WRONG scam') and stores it as feedback on the
    sender's most recent unfeedbacked message. Returns a reply string
    if this message was feedback, or None if it wasn't (so normal
    classification should proceed instead).
    """
    if not DB_ENABLED:
        return None

    words = text.strip().lower().split()
    if not words:
        return None

    keyword = words[0]
    if keyword not in ("correct", "wrong"):
        return None

    last_message = get_last_message_for_sender(sender)
    if last_message is None:
        return "Thanks, but I couldn't find a recent message from you to attach that feedback to."

    was_correct = keyword == "correct"
    correct_label = None
    valid_labels = {"scam", "fake_news", "legit", "suspicious"}
    if not was_correct and len(words) > 1 and words[1] in valid_labels:
        correct_label = words[1]

    try:
        save_user_feedback(
            message_id=str(last_message["_id"]),
            sender=sender,
            was_correct=was_correct,
            correct_label=correct_label,
        )
        mark_feedback_given(last_message["_id"])
    except Exception:
        return "Thanks for the feedback — but something went wrong saving it. Please try again later."

    if was_correct:
        return "✅ Thanks for confirming! This helps improve future detections."
    elif correct_label:
        return f"📝 Got it — noted as actually '{correct_label}'. Thanks for helping us improve!"
    else:
        return (
            "📝 Thanks for letting us know it was wrong! "
            "Reply with 'WRONG scam', 'WRONG fake_news', or 'WRONG legit' "
            "to tell us the correct label."
        )


def format_whatsapp_reply(verdict: dict) -> str:
    risk_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}
    emoji = risk_emoji.get(verdict["risk_level"], "⚪")
    label_display = {
        "scam": "SCAM",
        "fake_news": "LIKELY FAKE NEWS",
        "suspicious": "SUSPICIOUS",
        "legit": "LOOKS LEGITIMATE",
    }.get(verdict["final_label"], verdict["final_label"].upper())

    lines = [
        f"{emoji} *Verdict: {label_display}*",
        f"Confidence: {int(verdict['confidence'] * 100)}%",
        "",
        verdict["explanation"],
    ]

    if verdict["rule_signals"]["urls_found"]:
        lines.append("")
        lines.append("⚠️ Links detected — verify the domain before clicking.")

    lines.append("")
    lines.append("Reply CORRECT or WRONG to help us improve.")

    return "\n".join(lines)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)

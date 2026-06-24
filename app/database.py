import os
from datetime import datetime, timezone
from pymongo import MongoClient

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("MONGO_DB_NAME", "scam_detector")

_client = None
_db = None


def get_db():
    global _client, _db
    if _db is None:
        _client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        _db = _client[DB_NAME]
    return _db


def log_message(sender: str, text: str, verdict: dict):
    """Store every analyzed message + verdict for history/auditing/retraining."""
    db = get_db()
    doc = {
        "sender": sender,
        "text": text,
        "verdict": verdict,
        "created_at": datetime.now(timezone.utc),
    }
    result = db.messages.insert_one(doc)
    return str(result.inserted_id)


def add_known_scam_pattern(pattern: str, category: str, source: str = "community_report"):
    """Add a confirmed scam/fake-news pattern to the reference library."""
    db = get_db()
    db.known_patterns.insert_one({
        "pattern": pattern,
        "category": category,
        "source": source,
        "created_at": datetime.now(timezone.utc),
    })


def save_user_feedback(message_id: str, sender: str, was_correct: bool, correct_label: str = None):
    """Store user feedback on a verdict — useful for future model retraining."""
    db = get_db()
    db.feedback.insert_one({
        "message_id": message_id,
        "sender": sender,
        "was_correct": was_correct,
        "correct_label": correct_label,
        "created_at": datetime.now(timezone.utc),
    })


def get_recent_messages(sender: str = None, limit: int = 20):
    db = get_db()
    query = {"sender": sender} if sender else {}
    cursor = db.messages.find(query).sort("created_at", -1).limit(limit)
    return list(cursor)


def get_last_message_for_sender(sender: str):
    """
    Fetch the most recent message from this sender that hasn't been given
    feedback yet. Used to attach a CORRECT/WRONG reply to the right message.
    """
    db = get_db()
    doc = db.messages.find_one(
        {"sender": sender, "feedback_given": {"$ne": True}},
        sort=[("created_at", -1)],
    )
    return doc


def mark_feedback_given(message_id):
    from bson import ObjectId
    db = get_db()
    oid = message_id if isinstance(message_id, ObjectId) else ObjectId(message_id)
    db.messages.update_one({"_id": oid}, {"$set": {"feedback_given": True}})

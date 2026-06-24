"""
Pulls user feedback from MongoDB and merges corrected labels into the
training dataset, so the next `python train_model.py` run learns from
real user corrections.

Usage:
    python retrain_from_feedback.py

What it does:
- Finds all feedback where was_correct=False AND a correct_label was given
- Finds all feedback where was_correct=True (confirms the original ML label was right)
- Looks up the original message text for each
- Appends new rows to data/training_data.csv (skipping exact-text duplicates)

Run this periodically (e.g. weekly) as feedback accumulates, then retrain.
"""
import os
import pandas as pd
from bson import ObjectId
from app.database import get_db

DATA_PATH = os.path.join(os.path.dirname(__file__), "data", "training_data.csv")


def main():
    db = get_db()

    feedback_docs = list(db.feedback.find())
    if not feedback_docs:
        print("No feedback found yet. Nothing to merge.")
        return

    new_rows = []
    for fb in feedback_docs:
        message_id = fb.get("message_id")
        if not message_id:
            continue
        try:
            msg = db.messages.find_one({"_id": ObjectId(message_id)})
        except Exception:
            continue
        if not msg:
            continue

        text = msg.get("text", "").strip()
        if not text:
            continue

        if fb.get("was_correct"):
            # Original ML prediction was confirmed correct — reinforce it
            label = msg.get("verdict", {}).get("ml_prediction")
        else:
            # User gave a corrected label
            label = fb.get("correct_label")

        if label:
            new_rows.append({"text": text, "label": label})

    if not new_rows:
        print("No usable feedback rows found (missing labels or messages).")
        return

    new_df = pd.DataFrame(new_rows)
    existing_df = pd.read_csv(DATA_PATH)

    merged = pd.concat([existing_df, new_df], ignore_index=True)
    merged = merged.drop_duplicates(subset="text", keep="last")  # keep newest label if text repeats

    added_count = len(merged) - len(existing_df)
    merged.to_csv(DATA_PATH, index=False)

    print(f"Merged {len(new_rows)} feedback rows ({added_count} new after dedup).")
    print(f"Updated dataset size: {len(merged)}")
    print(merged["label"].value_counts())
    print("\nRun `python train_model.py` next to retrain on this updated data.")


if __name__ == "__main__":
    main()

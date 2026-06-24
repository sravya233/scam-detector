# AI-Powered Scam & Fake News Detector (WhatsApp)

Forward a suspicious message to a WhatsApp number → get back an instant verdict:
**Scam / Fake News / Suspicious / Legit**, with a confidence score and plain-English reasons.

## Tech Stack
- **Backend**: Python + FastAPI
- **ML/NLP**: scikit-learn (TF-IDF + Logistic Regression) + rule-based heuristics
- **Database**: MongoDB (message history, feedback loop, scam pattern library)
- **Messaging**: Twilio WhatsApp API

## How it works
1. A message is forwarded to your Twilio WhatsApp number.
2. Twilio sends a webhook POST to `/whatsapp/webhook`.
3. The message is checked two ways:
   - **ML classifier** (`app/classifier.py`) trained on labeled scam / fake_news / legit text
   - **Rule-based signals** (`app/rules.py`): urgency language, money-bait words ("you won", "claim now"), credential requests (OTP, Aadhar, bank details), viral-forward phrasing, shortened URLs
   - These are combined: if the ML model says "legit" but the heuristic risk score is high, the verdict is downgraded to "suspicious" rather than trusting a possibly-wrong model blindly.
4. The verdict + explanation is logged to MongoDB and sent back as a WhatsApp reply.
5. Users can reply CORRECT/WRONG (wire this into `/api/feedback`) to build a feedback loop for retraining.

## Project Structure
```
scam_detector/
├── app/
│   ├── main.py          # FastAPI app, Twilio webhook, REST API
│   ├── classifier.py     # Loads ML model, combines with rules, builds explanation
│   ├── rules.py           # Keyword/pattern heuristics
│   └── database.py       # MongoDB read/write helpers
├── data/
│   └── training_data.csv # Labeled sample dataset (scam / fake_news / legit)
├── models/                # classifier.joblib + vectorizer.joblib (generated)
├── train_model.py         # Trains and saves the ML model
├── requirements.txt
└── .env.example
```

## Setup

### 1. Install dependencies
```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Train the model
```bash
python train_model.py
```
This reads `data/training_data.csv` and saves `models/classifier.joblib` + `models/vectorizer.joblib`.

> ⚠️ The included dataset (~43 rows) is a **demo seed only**, meant to prove the pipeline works.
> For real-world accuracy, replace/expand it with a proper labeled dataset — e.g. public
> SMS spam/scam datasets, fact-checking sites' fake-news datasets, and your own collected
> WhatsApp forward examples — ideally several thousand rows per class.

### 3. Configure environment
Copy `.env.example` to `.env` and fill in:
```
MONGO_URI=mongodb://localhost:27017
MONGO_DB_NAME=scam_detector
DB_ENABLED=true
TWILIO_ACCOUNT_SID=your_sid
TWILIO_AUTH_TOKEN=your_token
TWILIO_WHATSAPP_NUMBER=whatsapp:+14155238886
```

### 4. Run the server
```bash
uvicorn app.main:app --reload --port 8000
```

### 5. Connect Twilio WhatsApp Sandbox
1. In Twilio Console → Messaging → Try it out → WhatsApp Sandbox.
2. Join the sandbox from your phone (send the join code shown).
3. Set the sandbox's "When a message comes in" webhook to:
   `https://<your-public-url>/whatsapp/webhook` (use ngrok for local testing: `ngrok http 8000`).
4. Forward any message to the sandbox number — you'll get a verdict back.

### 6. Test the REST API directly (no Twilio needed)
```bash
curl -X POST http://localhost:8000/api/check \
  -H "Content-Type: application/json" \
  -d '{"text": "Congratulations you won Rs 50,00,000, click here to claim now", "sender": "test_user"}'
```

## MongoDB Collections
- `messages` — every analyzed message + verdict + timestamp
- `feedback` — user CORRECT/WRONG responses, for retraining
- `known_patterns` — confirmed scam/fake-news patterns (community-reported or curated)

## Feedback Loop (now active!)
After every verdict, the WhatsApp reply asks the user to reply **CORRECT** or **WRONG**.
- **CORRECT** → confirms the ML model's prediction was right; saved to `feedback` collection.
- **WRONG** → asks the user to specify the correct label by replying `WRONG scam`, `WRONG fake_news`, or `WRONG legit`.
- Each reply is automatically attached to that sender's most recent un-feedbacked message (no message ID needed from the user).

To pull all accumulated feedback into your training data:
```bash
python retrain_from_feedback.py
```
This merges corrected/confirmed labels into `data/training_data.csv` (deduplicating by text, keeping the newest label). Then retrain:
```bash
python train_model.py
```
Run this periodically (e.g. weekly) as feedback accumulates from real usage.

## Roadmap / Next Steps
- **Phase 2**: Add link safety checks (Google Safe Browsing / VirusTotal API) for any URLs found
- **Phase 3**: OCR on forwarded images (Tesseract) to catch fake screenshots/posters
- **Phase 4**: Swap TF-IDF+LogReg for a fine-tuned transformer (DistilBERT) once you have a larger labeled dataset
- **Phase 5**: Build the CORRECT/WRONG reply parsing into the webhook to auto-populate `feedback` collection, then periodically retrain on corrected labels
- **Phase 6**: Community scam-pattern reporting — let users flag new scams to grow `known_patterns`

## Notes on accuracy
This MVP's classifier is intentionally simple (TF-IDF + Logistic Regression) so it's fast,
explainable, and easy to retrain on a laptop. The rule-based layer exists specifically to
catch obvious cases the ML model might miss with so little training data. As you collect
real flagged messages via the feedback loop, retrain `train_model.py` regularly — accuracy
will improve substantially with more (and more diverse) data per class.

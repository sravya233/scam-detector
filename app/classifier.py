import os
import joblib
from app.rules import rule_based_signals
from app.link_safety import check_urls

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.path.join(BASE_DIR, "models", "classifier.joblib")
VECTORIZER_PATH = os.path.join(BASE_DIR, "models", "vectorizer.joblib")

_clf = None
_vectorizer = None


def _load_model():
    global _clf, _vectorizer
    if _clf is None or _vectorizer is None:
        if not os.path.exists(MODEL_PATH):
            raise FileNotFoundError(
                "Model not found. Run `python train_model.py` first to train and save the model."
            )
        _clf = joblib.load(MODEL_PATH)
        _vectorizer = joblib.load(VECTORIZER_PATH)
    return _clf, _vectorizer


def classify_message(text: str) -> dict:
    """
    Returns a verdict combining ML prediction + rule-based heuristics + link safety check.
    """
    clf, vectorizer = _load_model()

    vec = vectorizer.transform([text])
    ml_pred = clf.predict(vec)[0]
    ml_probs = clf.predict_proba(vec)[0]
    classes = clf.classes_
    prob_map = {cls: round(float(p), 3) for cls, p in zip(classes, ml_probs)}

    signals = rule_based_signals(text)

    # Check any URLs found against Google Safe Browsing (no-ops if no API key set)
    link_check = check_urls(signals["urls_found"])

    # Combine: if heuristic risk score is high but ML says legit, flag as suspicious anyway
    final_label = ml_pred
    confidence = prob_map.get(ml_pred, 0.0)

    if ml_pred == "legit" and signals["heuristic_risk_score"] >= 0.5:
        final_label = "suspicious"
        confidence = signals["heuristic_risk_score"]

    # A confirmed-malicious URL overrides everything else — this is a hard signal
    if link_check["unsafe_urls"]:
        final_label = "scam"
        confidence = max(confidence, 0.95)

    risk_level = "low"
    if final_label in ("scam", "fake_news"):
        risk_level = "high"
    elif final_label == "suspicious":
        risk_level = "medium"

    explanation = build_explanation(final_label, signals, link_check)

    return {
        "input_text": text,
        "final_label": final_label,
        "risk_level": risk_level,
        "confidence": round(confidence, 2),
        "ml_prediction": ml_pred,
        "ml_probabilities": prob_map,
        "rule_signals": signals,
        "link_safety": link_check,
        "explanation": explanation,
    }


def build_explanation(label: str, signals: dict, link_check: dict = None) -> str:
    reasons = []
    if signals["urgency_words"]:
        reasons.append(f"uses urgency language ({', '.join(signals['urgency_words'][:3])})")
    if signals["money_bait_words"]:
        reasons.append(f"mentions prizes/money bait ({', '.join(signals['money_bait_words'][:3])})")
    if signals["credential_request_words"]:
        reasons.append(f"asks for sensitive info ({', '.join(signals['credential_request_words'][:3])})")
    if signals["fake_news_trigger_words"]:
        reasons.append("uses viral-forward / unverified-claim phrasing")
    if signals["has_shortened_url"]:
        reasons.append("contains a shortened/suspicious link")
    if link_check and link_check.get("unsafe_urls"):
        reasons.append("contains a link confirmed malicious by Google Safe Browsing")

    if label == "scam":
        base = "This message shows strong scam patterns."
    elif label == "fake_news":
        base = "This message resembles unverified or misleading news."
    elif label == "suspicious":
        base = "This message has suspicious traits, though not a confident match."
    else:
        base = "This message appears legitimate."

    if reasons:
        return f"{base} Reasons: " + "; ".join(reasons) + "."
    return base

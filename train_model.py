"""
Trains a TF-IDF + Logistic Regression classifier on labeled message data.
Classes: scam, fake_news, legit

Run: python train_model.py
Produces: models/classifier.joblib, models/vectorizer.joblib
"""
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report
import joblib
import os

DATA_PATH = os.path.join(os.path.dirname(__file__), "data", "training_data.csv")
MODEL_DIR = os.path.join(os.path.dirname(__file__), "models")
os.makedirs(MODEL_DIR, exist_ok=True)

def main():
    df = pd.read_csv(DATA_PATH)
    df = df.dropna()
    print(f"Loaded {len(df)} samples")
    print(df["label"].value_counts())

    X_train, X_test, y_train, y_test = train_test_split(
        df["text"], df["label"], test_size=0.25, random_state=42, stratify=df["label"]
    )

    vectorizer = TfidfVectorizer(
        max_features=3000,
        ngram_range=(1, 2),
        stop_words="english",
        lowercase=True,
    )
    X_train_vec = vectorizer.fit_transform(X_train)
    X_test_vec = vectorizer.transform(X_test)

    clf = LogisticRegression(max_iter=1000, class_weight="balanced")
    clf.fit(X_train_vec, y_train)

    preds = clf.predict(X_test_vec)
    print("\nClassification report:\n")
    print(classification_report(y_test, preds))

    joblib.dump(clf, os.path.join(MODEL_DIR, "classifier.joblib"))
    joblib.dump(vectorizer, os.path.join(MODEL_DIR, "vectorizer.joblib"))
    print(f"\nSaved model + vectorizer to {MODEL_DIR}")

if __name__ == "__main__":
    main()

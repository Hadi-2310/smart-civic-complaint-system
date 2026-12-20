"""Train and evaluate the Hybrid Semantic Embedding + TF-IDF Linear SVM classifier."""
import json
import time
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from dataset import DEPARTMENTS, MALAYALAM_TEST_SET, TRAINING_SAMPLES
from embedder import DEFAULT_EMBEDDING_MODEL, SemanticEmbedder
from preprocessor import preprocess_text
from translator import translate_to_english

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
MODEL_PATH = ARTIFACTS_DIR / "svm_classifier.joblib"
METRICS_PATH = ARTIFACTS_DIR / "metrics.json"


def compute_confidence_margin(decision_row: np.ndarray) -> float:
    """Compute margin between top-1 and top-2 SVM decision scores."""
    sorted_scores = np.sort(decision_row)
    if len(sorted_scores) < 2:
        return float(abs(sorted_scores[0]))
    return float(sorted_scores[-1] - sorted_scores[-2])


def build_pipeline() -> Pipeline:
    """Create Hybrid (Sentence Embeddings + TF-IDF) + cost-sensitive LinearSVC pipeline."""
    features = FeatureUnion(
        transformer_list=[
            ("semantic", SemanticEmbedder(model_name=DEFAULT_EMBEDDING_MODEL)),
            (
                "tfidf",
                TfidfVectorizer(
                    preprocessor=preprocess_text,
                    ngram_range=(1, 2),
                    sublinear_tf=True,
                    min_df=1,
                    max_features=10000,
                ),
            ),
        ],
        transformer_weights={"semantic": 1.0, "tfidf": 0.65},
    )
    return Pipeline(
        [
            ("features", features),
            (
                "svm",
                LinearSVC(
                    C=1.2,
                    class_weight="balanced",
                    random_state=42,
                    max_iter=5000,
                ),
            ),
        ]
    )


def train_and_evaluate() -> dict:
    """Train on stratified 80:20 split, run 5-fold CV, tune margin curve, and save artifacts."""
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    texts = [t for t, _ in TRAINING_SAMPLES]
    labels = [y for _, y in TRAINING_SAMPLES]
    classes = sorted(DEPARTMENTS.keys())

    X_train, X_test, y_train, y_test = train_test_split(
        texts,
        labels,
        test_size=0.20,
        random_state=42,
        stratify=labels,
    )

    eval_pipe = build_pipeline()
    eval_pipe.fit(X_train, y_train)
    y_pred = eval_pipe.predict(X_test)
    test_scores = eval_pipe.decision_function(X_test)
    test_margins = [compute_confidence_margin(row) for row in test_scores]

    threshold_curve = []
    for thresh in (0.10, 0.15, 0.20, 0.25, 0.35, 0.50):
        auto_idx = [i for i, m in enumerate(test_margins) if m >= thresh]
        review_share = round(1.0 - (len(auto_idx) / max(len(X_test), 1)), 4)
        auto_acc = (
            round(float(accuracy_score([y_test[i] for i in auto_idx], [y_pred[i] for i in auto_idx])), 4)
            if auto_idx
            else 1.0
        )
        threshold_curve.append(
            {
                "threshold": thresh,
                "manual_review_share": review_share,
                "auto_routed_accuracy": auto_acc,
            }
        )

    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(build_pipeline(), texts, labels, cv=skf, scoring="f1_macro")

    t0 = time.perf_counter()
    _ = eval_pipe.predict(X_test)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    avg_latency_ms = elapsed_ms / max(len(X_test), 1)

    full_pipe = build_pipeline()
    full_pipe.fit(texts, labels)

    en_refs = [en for _, en, _ in MALAYALAM_TEST_SET]
    ml_texts = [ml for ml, _, _ in MALAYALAM_TEST_SET]
    ml_true = [lbl for _, _, lbl in MALAYALAM_TEST_SET]
    en_acc = float(accuracy_score(ml_true, full_pipe.predict(en_refs)))
    ml_translated = [translate_to_english(t)[0] for t in ml_texts]
    ml_acc = float(accuracy_score(ml_true, full_pipe.predict(ml_translated)))

    payload = {
        "pipeline": full_pipe,
        "departments": DEPARTMENTS,
        "classes": list(full_pipe.classes_),
        "embedding_model": DEFAULT_EMBEDDING_MODEL,
    }
    joblib.dump(payload, MODEL_PATH)

    cm = confusion_matrix(y_test, y_pred, labels=classes).tolist()
    metrics = {
        "model_architecture": f"Hybrid ({DEFAULT_EMBEDDING_MODEL} + TF-IDF) + LinearSVC",
        "total_samples": len(texts),
        "train_samples": len(X_train),
        "test_samples": len(X_test),
        "classes": classes,
        "test_accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "macro_precision": round(float(precision_score(y_test, y_pred, average="macro", zero_division=0)), 4),
        "macro_recall": round(float(recall_score(y_test, y_pred, average="macro", zero_division=0)), 4),
        "macro_f1": round(float(f1_score(y_test, y_pred, average="macro", zero_division=0)), 4),
        "cv_5fold_macro_f1_mean": round(float(np.mean(cv_scores)), 4),
        "cv_5fold_macro_f1_std": round(float(np.std(cv_scores)), 4),
        "confusion_matrix": cm,
        "threshold_curve": threshold_curve,
        "classification_report": classification_report(y_test, y_pred, output_dict=True, zero_division=0),
        "avg_inference_ms": round(avg_latency_ms, 3),
        "malayalam_eval": {
            "samples": len(MALAYALAM_TEST_SET),
            "english_ref_accuracy": round(en_acc, 4),
            "translated_ml_accuracy": round(ml_acc, 4),
        },
    }

    METRICS_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


if __name__ == "__main__":
    results = train_and_evaluate()
    print(f"Saved model to {MODEL_PATH}")
    print(f"Architecture: {results['model_architecture']}")
    print(f"Test Accuracy: {results['test_accuracy']:.4f} | Macro F1: {results['macro_f1']:.4f}")
    print(f"5-Fold CV Macro F1: {results['cv_5fold_macro_f1_mean']:.4f} (+/- {results['cv_5fold_macro_f1_std']:.4f})")
    print(f"Avg inference latency: {results['avg_inference_ms']:.3f} ms/complaint")

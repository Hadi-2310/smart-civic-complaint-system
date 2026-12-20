"""Benchmark the Phase 2.1 Hybrid Classifier against real BBMP Bengaluru grievances."""
import csv
import json
import zlib
from collections import Counter
from pathlib import Path

import joblib
import requests
from sklearn.metrics import accuracy_score, classification_report, f1_score

BBMP_URL = "https://raw.githubusercontent.com/Vonter/bbmp-citizen-grievances/main/data/citizen-grievances.csv.gz"
ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
MODEL_PATH = ARTIFACTS_DIR / "svm_classifier.joblib"
OUT_PATH = ARTIFACTS_DIR / "bbmp_benchmark.json"

# Exact mapping of BBMP categories -> our 5 municipal departments
# Note: Water Supply (WSB) is handled by BWSSB in Bengaluru, not BBMP.
CATEGORY_MAP = {
    "Solid Waste (Garbage) Related": "GMC",
    "Electrical": "ELB",
    "Road Maintenance(Engg)": "PWD",
    "Storm  Water Drain(SWD)": "SWA",
}


def fetch_bbmp_sample(max_rows: int = 5000):
    """Stream the first max_rows rows from the public BBMP gzipped CSV without saving 31MB locally."""
    resp = requests.get(BBMP_URL, stream=True, timeout=20)
    resp.raise_for_status()
    dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
    buf = b""
    for chunk in resp.iter_content(chunk_size=65536):
        buf += dec.decompress(chunk)
        if buf.count(b"\n") >= max_rows + 1:
            break
    resp.close()
    lines = buf.decode("utf-8", errors="replace").splitlines()
    return list(csv.DictReader(lines[:-1]))[:max_rows]


def run_benchmark(max_rows: int = 5000) -> dict:
    payload = joblib.load(MODEL_PATH)
    pipeline = payload["pipeline"]

    rows = fetch_bbmp_sample(max_rows=max_rows)
    texts = []
    y_true = []
    subcat_counts = Counter()

    for row in rows:
        cat = (row.get("Category") or "").strip()
        sub = (row.get("Sub Category") or "").strip()
        if cat not in CATEGORY_MAP or not sub:
            continue
        # Sub Category "Road side drains" under Road Maintenance(Engg) is excluded from strict single-label check
        # because it genuinely spans PWD and SWA.
        if sub.lower() == "road side drains":
            continue
        texts.append(sub)
        y_true.append(CATEGORY_MAP[cat])
        subcat_counts[cat] += 1

    # Predict on unique Sub Category strings first for speed, then expand across all rows
    unique_texts = sorted(set(texts))
    unique_preds = dict(zip(unique_texts, pipeline.predict(unique_texts)))
    y_pred = [unique_preds[t] for t in texts]

    labels = sorted(set(y_true))
    acc = float(accuracy_score(y_true, y_pred))
    macro_f1 = float(f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0))

    # Show top misclassified unique Sub Category labels
    misclassified = []
    seen_sub = Counter()
    for t, yt, yp in zip(texts, y_true, y_pred):
        if yt != yp:
            seen_sub[(t, yt, yp)] += 1
    for (sub_txt, yt, yp), cnt in seen_sub.most_common(10):
        misclassified.append({"sub_category": sub_txt, "true": yt, "predicted": yp, "count": cnt})

    report = {
        "source": BBMP_URL,
        "rows_scanned": len(rows),
        "rows_evaluated": len(y_true),
        "class_distribution": dict(subcat_counts),
        "zero_shot_accuracy": round(acc, 4),
        "zero_shot_macro_f1": round(macro_f1, 4),
        "classification_report": classification_report(y_true, y_pred, labels=labels, output_dict=True, zero_division=0),
        "top_misclassified_subcategories": misclassified,
    }
    OUT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    res = run_benchmark(max_rows=5000)
    print(f"Scanned {res['rows_scanned']} rows | Evaluated {res['rows_evaluated']} mapped rows")
    print(f"Class distribution: {res['class_distribution']}")
    print(f"Zero-shot BBMP Accuracy: {res['zero_shot_accuracy']:.4f} | Macro F1: {res['zero_shot_macro_f1']:.4f}")
    print("Top misclassified subcategories:")
    for item in res["top_misclassified_subcategories"]:
        print(" ", item)

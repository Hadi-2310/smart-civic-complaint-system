"""Isolated Intelligence Layer: Flask ML Microservice (Phase 2.1: Preprocessing & Classification)."""
import io
import json
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import speech_recognition as sr
from flask import Flask, jsonify, request
from flask_cors import CORS
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from embedder import DEFAULT_EMBEDDING_MODEL, get_embedding_model
from preprocessor import preprocess_text
from train_model import METRICS_PATH, MODEL_PATH, compute_confidence_margin, train_and_evaluate
from translator import translate_to_english

app = Flask(__name__)
CORS(app)

DEFAULT_CONFIDENCE_THRESHOLD = float(os.environ.get("CONFIDENCE_THRESHOLD", "0.25"))

_MODEL_PAYLOAD: Dict[str, Any] = {}


def load_model() -> Dict[str, Any]:
    """Load trained Linear SVM artifact, training it automatically if missing."""
    global _MODEL_PAYLOAD
    if not _MODEL_PAYLOAD:
        if not MODEL_PATH.exists():
            train_and_evaluate()
        _MODEL_PAYLOAD = joblib.load(MODEL_PATH)
    return _MODEL_PAYLOAD


@app.route("/health", methods=["GET"])
def health():
    payload = load_model()
    return jsonify(
        {
            "status": "ok",
            "service": "ml-intelligence-layer",
            "phase": "2.1",
            "classes": payload["classes"],
        }
    )


@app.route("/metrics", methods=["GET"])
def metrics():
    load_model()
    if METRICS_PATH.exists():
        return jsonify(json.loads(METRICS_PATH.read_text(encoding="utf-8")))
    return jsonify({"error": "Metrics file not found"}), 404


CAUSE_HYPOTHESES = [
    {
        "department_code": "PWD",
        "short": "damaged road surface or potholes",
        "label": "Damaged road / potholes (PWD)",
        "anchor": "rainwater pooling in potholes, sunken asphalt, or damaged road surface and footpath",
        "append": "due to damaged road surface and potholes",
    },
    {
        "department_code": "SWA",
        "short": "a blocked stormwater drain or overflowing sewer",
        "label": "Blocked drain / sewage overflow (SWA)",
        "anchor": "waterlogging or foul smell from a blocked stormwater drain, clogged culvert, or open manhole",
        "append": "because the roadside stormwater drain or sewer is blocked",
    },
    {
        "department_code": "WSB",
        "short": "a burst or leaking drinking-water pipe",
        "label": "Drinking water pipe leak (WSB)",
        "anchor": "clean drinking water leaking or bursting from a municipal supply pipe or tap",
        "append": "from a leaking or burst drinking water supply pipe",
    },
    {
        "department_code": "GMC",
        "short": "uncollected garbage or rotting waste",
        "label": "Uncollected garbage / waste (GMC)",
        "anchor": "foul stench from uncollected garbage pile, overflowing dustbin, or dumped waste",
        "append": "from uncollected garbage and rotting waste",
    },
    {
        "department_code": "ELB",
        "short": "an electrical pole, live wire, or power fault",
        "label": "Electrical wire / pole hazard (ELB)",
        "anchor": "fallen electric pole, exposed live wire, sparking transformer, or streetlight outage",
        "append": "involving electricity pole, live wire, or power hazard",
    },
]

_CAUSE_VECTORS: Optional[np.ndarray] = None


def _get_cause_vectors() -> Optional[np.ndarray]:
    global _CAUSE_VECTORS
    if _CAUSE_VECTORS is not None:
        return _CAUSE_VECTORS
    model = get_embedding_model(DEFAULT_EMBEDDING_MODEL)
    if model is None:
        return None
    vecs = np.array(list(model.embed([h["anchor"] for h in CAUSE_HYPOTHESES])), dtype=np.float32)
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    _CAUSE_VECTORS = vecs / norms
    return _CAUSE_VECTORS


def _build_followup(
    translated_text: str,
    candidates: List[Dict[str, Any]],
    needs_review: bool,
) -> Tuple[Optional[str], List[Dict[str, str]]]:
    """
    Dynamically generate a single follow-up question grounded in the complaint text itself
    and the semantically closest competing root causes (no canned multi-question surveys).
    """
    if not needs_review:
        return None, []

    snippet = translated_text.strip().rstrip(".")
    if len(snippet) > 90:
        snippet = snippet[:87].rsplit(" ", 1)[0] + "..."

    cause_vecs = _get_cause_vectors()
    model = get_embedding_model(DEFAULT_EMBEDDING_MODEL)

    selected: List[Dict[str, str]] = []
    if cause_vecs is not None and model is not None:
        q_vec = np.array(list(model.embed([translated_text])), dtype=np.float32)[0]
        q_norm = np.linalg.norm(q_vec) or 1.0
        q_vec = q_vec / q_norm
        sims = cause_vecs @ q_vec
        ranked_cause_idx = np.argsort(sims)[::-1]

        top_codes = {c["department_code"] for c in candidates[:2]}
        # Keep top 2-3 causes that either match top semantic similarity or top SVM candidates
        for idx in ranked_cause_idx:
            hyp = CAUSE_HYPOTHESES[int(idx)]
            sim_val = float(sims[int(idx)])
            if len(selected) < 2 or (len(selected) == 2 and (sim_val >= 0.35 or hyp["department_code"] in top_codes)):
                selected.append(hyp)
            if len(selected) >= 3:
                break
    else:
        top_codes = [c["department_code"] for c in candidates[:2]]
        selected = [h for h in CAUSE_HYPOTHESES if h["department_code"] in top_codes]
        if len(selected) < 2:
            selected = CAUSE_HYPOTHESES[:3]

    phrases = [h["short"] for h in selected]
    if len(phrases) == 2:
        joined = f"{phrases[0]} or {phrases[1]}"
    else:
        joined = f"{', '.join(phrases[:-1])}, or {phrases[-1]}"

    question = f'About "{snippet}" — is this caused by {joined}?'
    options = [{"label": h["label"], "append": h["append"]} for h in selected]
    return question, options


@app.route("/classify", methods=["POST"])
def classify():
    """
    Translate (if non-English), preprocess (NLTK), vectorize (Hybrid Embeddings + TF-IDF),
    and classify with cost-sensitive Linear SVM. Supports optional citizen follow-up clarification.
    """
    data = request.get_json(silent=True) or {}
    raw_text = (data.get("text") or "").strip()
    clarification = (data.get("clarification") or "").strip()
    if not raw_text:
        return jsonify({"error": "Complaint text is required"}), 400

    threshold = float(data.get("confidence_threshold", DEFAULT_CONFIDENCE_THRESHOLD))
    payload = load_model()
    pipeline = payload["pipeline"]
    departments = payload["departments"]
    classes = payload["classes"]

    t_trans_start = time.perf_counter()
    translated_text, language_detected, was_translated = translate_to_english(raw_text)
    if clarification:
        clar_en, _, _ = translate_to_english(clarification)
        combined_en = f"{translated_text}. Root cause: {clar_en}"
    else:
        combined_en = translated_text
    translation_ms = (time.perf_counter() - t_trans_start) * 1000.0

    t_inf_start = time.perf_counter()
    cleaned_tokens_text = preprocess_text(combined_en)
    decision_scores = pipeline.decision_function([combined_en])[0]
    ranked_indices = np.argsort(decision_scores)[::-1]
    pred_idx = int(ranked_indices[0])
    second_idx = int(ranked_indices[1]) if len(ranked_indices) > 1 else pred_idx
    dept_code = classes[pred_idx]
    second_code = classes[second_idx]
    top1_score = float(decision_scores[pred_idx])
    margin = compute_confidence_margin(decision_scores)

    confidence_norm = float(1.0 / (1.0 + np.exp(-margin)))
    too_short = len(cleaned_tokens_text.split()) < 2
    low_margin = margin < threshold
    out_of_margin = top1_score < 0.0
    needs_review = bool(low_margin or too_short or out_of_margin)

    candidates = [
        {
            "department_code": classes[int(idx)],
            "department_name": departments.get(classes[int(idx)], classes[int(idx)]),
            "score": round(float(decision_scores[int(idx)]), 4),
        }
        for idx in ranked_indices[:2]
    ]

    followup_question, followup_options = _build_followup(combined_en, candidates, needs_review)

    if too_short:
        review_reason = "Insufficient descriptive keywords after preprocessing"
    elif low_margin:
        review_reason = (
            f"Ambiguous between {departments.get(dept_code, dept_code)} and "
            f"{departments.get(second_code, second_code)} (margin {margin:.3f} < {threshold})"
        )
    elif out_of_margin:
        review_reason = "Low decision certainty — needs clarification or manual review"
    else:
        review_reason = None

    inference_ms = (time.perf_counter() - t_inf_start) * 1000.0

    scores_map = {
        cls: round(float(score), 4)
        for cls, score in zip(classes, decision_scores)
    }

    return jsonify(
        {
            "department_code": dept_code,
            "department_name": departments.get(dept_code, dept_code),
            "confidence": round(confidence_norm, 3),
            "margin": round(margin, 4),
            "needs_review": needs_review,
            "review_reason": review_reason,
            "candidates": candidates,
            "clarification_prompt": followup_question,
            "clarification_options": followup_options,
            "followup_question": followup_question,
            "followup_options": followup_options,
            "language_detected": language_detected,
            "was_translated": was_translated,
            "translated_text": combined_en if clarification else translated_text,
            "preprocessed_text": cleaned_tokens_text,
            "inference_ms": round(inference_ms, 2),
            "translation_ms": round(translation_ms, 2),
            "scores": scores_map,
        }
    )


def _recognize_lang(recognizer: sr.Recognizer, audio_data: sr.AudioData, lang: str) -> Tuple[Optional[str], float]:
    """Run speech recognition for a single BCP-47 language code, returning (transcript, confidence)."""
    try:
        raw = recognizer.recognize_google(audio_data, language=lang, show_all=True)
        if isinstance(raw, dict) and raw.get("alternative"):
            best = raw["alternative"][0]
            transcript = (best.get("transcript") or "").strip()
            conf = float(best.get("confidence", 0.75))
            if transcript:
                return transcript, conf
    except sr.UnknownValueError:
        return None, 0.0
    except sr.RequestError as exc:
        raise RuntimeError(f"Speech service error: {exc}") from exc
    return None, 0.0


@app.route("/transcribe", methods=["POST"])
def transcribe():
    """Transcribe uploaded WAV audio in Malayalam, English, or auto-detect mode."""
    audio_file = request.files.get("audio")
    if not audio_file:
        return jsonify({"error": "Audio WAV file is required"}), 400

    lang_mode = (request.form.get("language") or "auto").strip()
    audio_bytes = audio_file.read()
    if len(audio_bytes) < 44:
        return jsonify({"error": "Recorded audio is empty"}), 400

    recognizer = sr.Recognizer()
    try:
        with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
            audio_data = recognizer.record(source)
    except Exception:
        return jsonify({"error": "Invalid WAV audio format"}), 400

    try:
        if lang_mode == "auto":
            ml_text, ml_conf = _recognize_lang(recognizer, audio_data, "ml-IN")
            en_text, en_conf = _recognize_lang(recognizer, audio_data, "en-IN")
            if ml_text and (not en_text or ml_conf >= en_conf):
                transcript, detected_lang, conf = ml_text, "Malayalam", ml_conf
            elif en_text:
                transcript, detected_lang, conf = en_text, "English", en_conf
            else:
                return jsonify({"error": "Could not understand speech in Malayalam or English. Please speak clearly and try again."}), 422
        else:
            transcript, conf = _recognize_lang(recognizer, audio_data, lang_mode)
            if not transcript and lang_mode == "en-IN":
                transcript, conf = _recognize_lang(recognizer, audio_data, "en-US")
            if not transcript:
                return jsonify({"error": f"Could not recognize speech for {lang_mode}. Please speak clearly and try again."}), 422
            detected_lang = "Malayalam" if lang_mode.startswith("ml") else "English"
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 503

    translated_text, lang_name, was_translated = translate_to_english(transcript)
    return jsonify(
        {
            "transcript": transcript,
            "language_detected": lang_name if detected_lang == "Malayalam" else detected_lang,
            "was_translated": was_translated,
            "translated_text": translated_text,
            "confidence": round(conf, 3),
        }
    )


@app.route("/similarity", methods=["POST"])
def similarity():
    """
    Compute hybrid (sentence embedding + TF-IDF) cosine similarity between a query complaint
    and open candidate complaints for duplicate detection.
    """
    data = request.get_json(silent=True) or {}
    query = (data.get("query") or "").strip()
    candidates = data.get("candidates") or []
    sim_threshold = float(data.get("threshold", 0.55))

    if not query or not candidates:
        return jsonify({"matches": [], "duplicate_count": 0})

    cand_texts = [str(c.get("text") or "").strip() for c in candidates]
    corpus = [query] + cand_texts

    # TF-IDF cosine similarity
    tfidf_sims = np.zeros(len(candidates), dtype=np.float32)
    try:
        vectorizer = TfidfVectorizer(preprocessor=preprocess_text, ngram_range=(1, 2))
        matrix = vectorizer.fit_transform(corpus)
        tfidf_sims = cosine_similarity(matrix[0:1], matrix[1:]).flatten()
    except ValueError:
        pass

    # Semantic cosine similarity (catches paraphrased duplicates!)
    sem_sims = np.zeros(len(candidates), dtype=np.float32)
    model = get_embedding_model(DEFAULT_EMBEDDING_MODEL)
    if model is not None:
        vecs = np.array(list(model.embed(corpus)), dtype=np.float32)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        vecs = vecs / norms
        sem_sims = vecs[1:] @ vecs[0]

    matches = []
    for cand, t_sim, s_sim in zip(candidates, tfidf_sims, sem_sims):
        combined_sim = float(max(t_sim, s_sim)) if model is not None else float(t_sim)
        if combined_sim >= sim_threshold:
            matches.append(
                {
                    "id": cand.get("id"),
                    "ticket_no": cand.get("ticket_no"),
                    "similarity": round(combined_sim, 4),
                    "tfidf_similarity": round(float(t_sim), 4),
                    "semantic_similarity": round(float(s_sim), 4),
                }
            )

    matches.sort(key=lambda m: -m["similarity"])
    return jsonify({"matches": matches, "duplicate_count": len(matches)})


if __name__ == "__main__":
    load_model()
    port = int(os.environ.get("ML_PORT", "5001"))
    app.run(host="0.0.0.0", port=port, debug=False)

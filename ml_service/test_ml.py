"""Unit and evaluation tests for Phase 2.1 Intelligence Layer."""
import io
import wave
from unittest.mock import patch

from app import app
from preprocessor import preprocess_text
from train_model import train_and_evaluate
from translator import _glossary_fallback


def _make_dummy_wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 1600)
    return buf.getvalue()


def test_preprocess_removes_stopwords_and_markup():
    out = preprocess_text("<b>Please</b> fix the broken potholes near schools!")
    assert "pothole" in out
    assert "school" in out
    assert "please" not in out
    assert "<b>" not in out


def test_training_meets_phase_2_targets():
    metrics = train_and_evaluate()
    assert metrics["test_accuracy"] >= 0.85
    assert metrics["macro_f1"] >= 0.80
    assert len(metrics["threshold_curve"]) >= 4


def test_classification_and_low_confidence_routing():
    client = app.test_client()
    resp = client.post(
        "/classify",
        json={"text": "Exposed live electric wire hanging near primary school gate"},
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["department_code"] == "ELB"
    assert body["language_detected"] == "English"
    assert body["needs_review"] is False

    vague = client.post("/classify", json={"text": "issue problem"})
    assert vague.status_code == 200
    assert vague.get_json()["needs_review"] is True


def test_malayalam_translation_classification():
    client = app.test_client()
    resp = client.post(
        "/classify",
        json={"text": "സ്കൂൾ ഗേറ്റിന് സമീപം റോഡിൽ വലിയ കുഴി അപകടം ഉണ്ടാക്കുന്നു"},
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["language_detected"] == "Malayalam"
    assert body["was_translated"] is True
    assert body["department_code"] == "PWD"


def test_malayalam_road_waterlogging_does_not_misroute_to_water_supply():
    sample = "മഴ പെയ്യുമ്പോൾ ഈ റോഡിൽ വെള്ളം കെട്ടി നിൽക്കുന്നു"
    fallback_en = _glossary_fallback(sample)
    assert "waterlogging" in fallback_en
    assert "road" in fallback_en

    client = app.test_client()
    resp = client.post("/classify", json={"text": sample})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["language_detected"] == "Malayalam"
    assert body["department_code"] == "PWD"
    assert body["needs_review"] is False


def test_semantic_ambiguity_and_negation_handling():
    client = app.test_client()

    # Ambiguous rain-on-road near house should dynamically reference the complaint itself
    ambig = client.post(
        "/classify",
        json={"text": "Water accumulates on the road in front of my house when it rains."},
    ).get_json()
    assert ambig["needs_review"] is True
    assert ambig["followup_question"] is not None
    assert "Water accumulates" in ambig["followup_question"]
    assert len(ambig["followup_options"]) >= 2

    # Citizen follow-up clarification resolves ambiguity automatically (reducing manual review)
    clarified = client.post(
        "/classify",
        json={
            "text": "Water accumulates on the road in front of my house when it rains.",
            "clarification": "because the roadside stormwater drain is blocked",
        },
    ).get_json()
    assert clarified["department_code"] == "SWA"
    assert clarified["needs_review"] is False

    # Disambiguated to blocked drain -> Sewage Authority (SWA)
    drain = client.post(
        "/classify",
        json={"text": "Water accumulates on the road when it rains because the drain is blocked."},
    ).get_json()
    assert drain["department_code"] == "SWA"
    assert drain["needs_review"] is False

    # Negation ("not a water pipe leak") -> Roads (PWD)
    neg = client.post(
        "/classify",
        json={"text": "It is not a water pipe leak, the road asphalt is sunken."},
    ).get_json()
    assert neg["department_code"] == "PWD"
    assert neg["needs_review"] is False

    # Short Malayalam drain follow-up reply must not mistranslate "ഓട" as "door"
    ml_clar = client.post(
        "/classify",
        json={
            "text": "റോഡിൽ മഴ പെയ്യുമ്പോൾ വെള്ളം കെട്ടിക്കിടക്കുന്നു.",
            "clarification": "ഓട അടഞ്ഞിരിക്കുകയാണ്",
        },
    ).get_json()
    assert "drain" in ml_clar["translated_text"].lower()
    assert ml_clar["department_code"] == "SWA"
    assert ml_clar["needs_review"] is False


def test_transcribe_auto_detect_malayalam_and_english():
    client = app.test_client()
    wav_bytes = _make_dummy_wav()

    with patch("app._recognize_lang") as mock_rec:
        mock_rec.side_effect = [
            ("റോഡിൽ വലിയ കുഴി", 0.91),
            ("road pothole", 0.62),
        ]
        res = client.post(
            "/transcribe",
            data={"audio": (io.BytesIO(wav_bytes), "voice.wav"), "language": "auto"},
            content_type="multipart/form-data",
        )
        assert res.status_code == 200
        body = res.get_json()
        assert body["language_detected"] == "Malayalam"
        assert body["was_translated"] is True
        assert body["transcript"] == "റോഡിൽ വലിയ കുഴി"

    with patch("app._recognize_lang") as mock_rec:
        mock_rec.side_effect = [
            (None, 0.0),
            ("Broken water pipe near school", 0.89),
        ]
        res2 = client.post(
            "/transcribe",
            data={"audio": (io.BytesIO(wav_bytes), "voice.wav"), "language": "auto"},
            content_type="multipart/form-data",
        )
        assert res2.status_code == 200
        body2 = res2.get_json()
        assert body2["language_detected"] == "English"
        assert body2["transcript"] == "Broken water pipe near school"


def test_similarity_endpoint_detects_duplicates():
    client = app.test_client()
    res = client.post(
        "/similarity",
        json={
            "query": "Large pothole near the school gate causing accidents",
            "candidates": [
                {"id": 1, "ticket_no": "SCC-2026-0123", "text": "Huge crater on road outside school entrance"},
                {"id": 2, "ticket_no": "SCC-2026-0124", "text": "Transformer sparking near market square"},
            ],
            "threshold": 0.55,
        },
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["duplicate_count"] >= 1
    assert body["matches"][0]["ticket_no"] == "SCC-2026-0123"

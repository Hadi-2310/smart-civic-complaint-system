"""Unit and evaluation tests for Phase 2.1 Intelligence Layer."""
from app import app
from preprocessor import preprocess_text
from train_model import train_and_evaluate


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

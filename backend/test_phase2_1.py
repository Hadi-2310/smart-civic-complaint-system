"""Integration tests for Phase 2.1: Intake, Validation, Classification & Manual Review."""
import io
from unittest.mock import patch
import pytest

from app import create_app


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_phase2_1.db"
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "UPLOAD_DIR": str(tmp_path / "uploads"),
        }
    )
    with app.test_client() as c:
        yield c


def test_input_validation_rules(client):
    short_res = client.post(
        "/api/complaints",
        json={"text": "short", "latitude": 8.697, "longitude": 76.815},
    )
    assert short_res.status_code == 400

    bad_gps = client.post(
        "/api/complaints",
        json={"text": "Broken water pipe leaking onto main road", "latitude": 120.0, "longitude": 76.8},
    )
    assert bad_gps.status_code == 400


def test_multipart_intake_with_photo_and_instant_ticket(client):
    res = client.post(
        "/api/complaints",
        data={
            "text": "<b>Large pothole</b> near school entrance causing accidents daily.",
            "input_mode": "text",
            "latitude": "8.6970",
            "longitude": "76.8150",
            "ward": "Ward 14",
            "photos": (io.BytesIO(b"fake-jpg-bytes"), "pothole.jpg"),
        },
        content_type="multipart/form-data",
    )
    assert res.status_code == 201
    body = res.get_json()
    assert body["ticket_no"].startswith("SCC-")
    assert "<b>" not in body["description_original"]
    assert body["department_code"] == "PWD"
    assert len(body["attachments"]) == 1


def test_manual_review_confirmation_by_officer(client):
    login_res = client.post(
        "/api/auth/login",
        json={"email": "officer.roads@civic.local", "password": "officer123"},
    )
    token = login_res.get_json()["token"]

    review_res = client.patch(
        "/api/complaints/SCC-2026-0125/review",
        headers={"Authorization": f"Bearer {token}"},
        json={"department_code": "SWA"},
    )
    assert review_res.status_code == 200
    updated = review_res.get_json()
    assert updated["department_code"] == "SWA"
    assert updated["needs_review"] is False
    assert updated["status"] == "Classified"


def test_transcribe_proxy_endpoint(client):
    with patch("app.transcribe_audio", return_value=({"transcript": "Large pothole", "language_detected": "English"}, 200)):
        res = client.post(
            "/api/transcribe",
            data={"audio": (io.BytesIO(b"RIFF0000WAVEfmt "), "voice.wav"), "language": "auto"},
            content_type="multipart/form-data",
        )
        assert res.status_code == 200
        assert res.get_json()["transcript"] == "Large pothole"

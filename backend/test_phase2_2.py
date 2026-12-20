"""Unit and integration tests for Phase 2.2: Priority Scoring & Min-Heap Queue."""
from datetime import timedelta
from unittest.mock import patch

import pytest

from app import create_app
from models import Complaint, PoiLocation, db, utcnow
from services.priority_engine import (
    MinHeapPriorityQueue,
    compute_location_risk,
    compute_severity,
    compute_weighted_priority,
    priority_queue,
)


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_phase2_2.db"
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "UPLOAD_DIR": str(tmp_path / "uploads"),
        }
    )
    with app.test_client() as c:
        c.app = app
        yield c


def test_min_heap_lazy_deletion_and_ordering():
    q = MinHeapPriorityQueue()
    now = utcnow()
    q.push_or_update(10, 42.5, now)
    q.push_or_update(20, 81.0, now)
    q.push_or_update(10, 93.25, now)  # stale entry 42.5 must be skipped
    assert q.peek_top() == (10, 93.25)
    assert q.pop_top() == (10, 93.25)
    assert q.pop_top() == (20, 81.0)
    assert q.pop_top() is None


def test_severity_lexicon_location_risk_and_weighted_formula():
    s_high, band_h, phrase = compute_severity("Exposed live wire near school", "Low")
    assert s_high == 1.0 and band_h == "High" and phrase == "live wire"

    s_base, band_b, _ = compute_severity("General service request", "Low")
    assert s_base == 0.3 and band_b == "Low"

    school = PoiLocation(osm_id=1, poi_type="school", name="Test School", latitude=8.6972, longitude=76.8152, risk_weight=1.0)
    near_risk, near_lbl = compute_location_risk(8.6970, 76.8150, [school])
    far_risk, _ = compute_location_risk(8.7500, 76.8800, [school])
    assert near_risk == 1.0 and "school" in near_lbl.lower()
    assert far_risk == 0.0

    # P = 100 * (0.40*1.0 + 0.25*0.6 + 0.20*1.0 + 0.15*0.5) = 82.5
    score = compute_weighted_priority(1.0, 0.6, 1.0, 0.5)
    assert score == 82.5

    # Life-safety floor: fresh critical hazard far from POIs still enters High risk (>= 70)
    s_snap, band_snap, phrase_snap = compute_severity("Power cable snapped across road", "Low")
    assert s_snap == 1.0 and band_snap == "High" and phrase_snap == "snapped"
    assert compute_weighted_priority(1.0, 0.0, 0.0, 0.0) == 70.0
    assert compute_weighted_priority(0.6, 0.0, 0.0, 0.0) == 24.0


def test_queue_scoped_to_officer_department(client):
    login_res = client.post(
        "/api/auth/login",
        json={"email": "officer.roads@civic.local", "password": "officer123"},
    )
    token = login_res.get_json()["token"]

    res = client.get("/api/queue?department=ELB", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    body = res.get_json()
    assert body["scoped_department_code"] == "PWD"
    assert len(body["items"]) >= 1
    assert all(item["department_code"] == "PWD" for item in body["items"])


def test_queue_endpoint_orders_highest_priority_first(client):
    res = client.get("/api/queue")
    assert res.status_code == 200
    body = res.get_json()
    scores = [item["priority_score"] for item in body["items"]]
    assert len(scores) >= 5
    assert scores == sorted(scores, reverse=True)
    assert body["summary"]["top_ticket_no"] == body["items"][0]["ticket_no"]


def test_duplicate_detection_increases_priority_score(client):
    with patch(
        "app.classify_complaint",
        return_value={
            "department_code": "PWD",
            "department_name": "Roads (PWD)",
            "confidence": 0.9,
            "needs_review": False,
            "language_detected": "English",
            "was_translated": False,
            "translated_text": "Large pothole near the school gate, causing accidents.",
        },
    ), patch(
        "app.find_text_duplicates",
        return_value=[{"id": 1, "ticket_no": "SCC-2026-0123", "similarity": 0.96}],
    ):
        res = client.post(
            "/api/complaints",
            json={
                "text": "Large pothole near the school gate, causing accidents.",
                "latitude": 8.6970,
                "longitude": 76.8150,
                "ward": "Ward 14",
            },
        )
        assert res.status_code == 201
        item = res.get_json()
        assert item["duplicate_count"] == 1
        assert item["duplicate_score"] == 0.2
        assert item["priority_score"] > 50.0

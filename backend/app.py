"""Application Layer (Phase 2.1): Intake, Preprocessing, Auth, and ML Classification REST API."""
import os
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from typing import Optional

import jwt
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from models import (
    Complaint,
    ComplaintAttachment,
    Department,
    PoiLocation,
    PriorityWeight,
    StatusHistory,
    UserAccount,
    db,
    utcnow,
)
from services.ml_client import classify_complaint, find_text_duplicates, get_ml_metrics, transcribe_audio
from services.priority_engine import (
    compute_age_score,
    compute_location_risk,
    compute_severity,
    compute_weighted_priority,
    haversine_meters,
    priority_queue,
    risk_band_label,
    severity_band_from_score,
)
from services.seed_data import seed_database

ALLOWED_IMAGE_EXTS = {"png", "jpg", "jpeg"}
_OTP_STORE = {}
_RATE_BUCKETS = defaultdict(deque)
_RATE_LOCK = threading.Lock()


def _is_rate_limited(bucket_key: str, max_requests: int = 30, window_sec: int = 60) -> bool:
    """Simple thread-safe sliding-window in-memory rate limiter."""
    now_ts = time.monotonic()
    with _RATE_LOCK:
        dq = _RATE_BUCKETS[bucket_key]
        while dq and (now_ts - dq[0]) > window_sec:
            dq.popleft()
        if len(dq) >= max_requests:
            return True
        dq.append(now_ts)
        return False


def mask_phone(phone: str) -> str:
    digits = re.sub(r"\s+", "", phone or "")
    if len(digits) <= 6:
        return "***"
    return f"{digits[:5]}*** **{digits[-3:]}"


def mask_email(email: str) -> str:
    if "@" not in (email or ""):
        return "***"
    local, domain = email.split("@", 1)
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}***@{domain}"


def create_app(test_config: Optional[dict] = None) -> Flask:
    app = Flask(__name__)

    base_dir = Path(__file__).resolve().parent
    default_db = f"sqlite:///{(base_dir / 'civic_sense.db').as_posix()}"

    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", default_db)
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "smart-civic-dev-secret")
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
    app.config["UPLOAD_DIR"] = os.environ.get("UPLOAD_DIR", str(base_dir / "uploads"))

    if test_config:
        app.config.update(test_config)

    Path(app.config["UPLOAD_DIR"]).mkdir(parents=True, exist_ok=True)

    CORS(app, resources={r"/api/*": {"origins": "*"}})
    db.init_app(app)

    with app.app_context():
        db.create_all()
        seed_database(app)

    def make_token(user: UserAccount) -> str:
        payload = {
            "user_id": user.user_id,
            "role": user.role,
            "email": user.email,
            "exp": datetime.now(timezone.utc) + timedelta(days=7),
        }
        return jwt.encode(payload, app.config["SECRET_KEY"], algorithm="HS256")

    def get_current_user() -> Optional[UserAccount]:
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return None
        token = auth_header.split(" ", 1)[1].strip()
        try:
            decoded = jwt.decode(token, app.config["SECRET_KEY"], algorithms=["HS256"])
            return db.session.get(UserAccount, decoded.get("user_id"))
        except Exception:
            return None

    def require_auth(roles=None):
        def decorator(fn):
            @wraps(fn)
            def wrapper(*args, **kwargs):
                user = get_current_user()
                if not user:
                    return jsonify({"error": "Authentication required"}), 401
                if roles and user.role not in roles:
                    return jsonify({"error": "Insufficient permissions"}), 403
                return fn(user, *args, **kwargs)

            return wrapper

        return decorator

    def serialize_user(user: UserAccount) -> dict:
        return {
            "user_id": user.user_id,
            "full_name": user.full_name,
            "phone_masked": mask_phone(user.phone),
            "email_masked": mask_email(user.email),
            "email": user.email,
            "role": user.role,
            "department_id": user.department_id,
            "preferred_language": user.preferred_language,
        }

    def _active_weights():
        pw = PriorityWeight.query.filter_by(is_active=True).order_by(PriorityWeight.weight_id.desc()).first()
        if not pw:
            return 0.40, 0.25, 0.20, 0.15
        return float(pw.w_severity), float(pw.w_duplicate), float(pw.w_location), float(pw.w_age)

    def serialize_complaint(comp: Complaint) -> dict:
        history = (
            StatusHistory.query.filter_by(complaint_id=comp.complaint_id)
            .order_by(StatusHistory.changed_at.asc())
            .all()
        )
        attachments = ComplaintAttachment.query.filter_by(complaint_id=comp.complaint_id).all()
        pois = PoiLocation.query.all()
        _, loc_reason = compute_location_risk(comp.latitude, comp.longitude, pois)
        return {
            "complaint_id": comp.complaint_id,
            "ticket_no": comp.ticket_no,
            "description_original": comp.description_original,
            "description_en": comp.description_en,
            "input_mode": comp.input_mode,
            "language_detected": comp.language_detected,
            "latitude": comp.latitude,
            "longitude": comp.longitude,
            "ward": comp.ward,
            "department_id": comp.department_id,
            "department": comp.department.name if comp.department else "",
            "department_code": comp.department.code if comp.department else "",
            "confidence": round(comp.confidence, 3),
            "needs_review": comp.needs_review,
            "severity_score": round(float(comp.severity_score or 0.3), 3),
            "severity_band": severity_band_from_score(float(comp.severity_score or 0.3)),
            "duplicate_count": int(comp.duplicate_count or 0),
            "duplicate_score": round(float(comp.duplicate_score or 0.0), 3),
            "location_risk": round(float(comp.location_risk or 0.0), 3),
            "location_reason": loc_reason or "Standard civic zone",
            "age_score": round(float(comp.age_score or 0.0), 3),
            "priority_score": round(float(comp.priority_score or 0.0), 2),
            "risk_band": risk_band_label(float(comp.priority_score or 0.0)),
            "status": comp.status,
            "created_at": comp.created_at.isoformat() + "Z",
            "timeline": [
                {
                    "status": h.new_status,
                    "remark": h.remark,
                    "time": h.changed_at.strftime("%H:%M"),
                    "timestamp": h.changed_at.isoformat() + "Z",
                }
                for h in history
            ],
            "attachments": [
                {"attachment_id": a.attachment_id, "file_url": a.file_url, "media_type": a.media_type}
                for a in attachments
            ],
        }

    # -------------------- Health & Reference --------------------
    @app.route("/api/health", methods=["GET"])
    def health():
        return jsonify({"status": "ok", "phase": "2.2", "complaints": Complaint.query.count(), "queue_size": len(priority_queue)})

    @app.route("/api/pois", methods=["GET"])
    def list_pois():
        pois = PoiLocation.query.all()
        return jsonify(
            [
                {
                    "poi_id": p.poi_id,
                    "poi_type": p.poi_type,
                    "name": p.name,
                    "latitude": p.latitude,
                    "longitude": p.longitude,
                    "risk_weight": p.risk_weight,
                }
                for p in pois
            ]
        )

    @app.route("/api/departments", methods=["GET"])
    def list_departments():
        depts = Department.query.order_by(Department.department_id).all()
        return jsonify(
            [
                {
                    "department_id": d.department_id,
                    "name": d.name,
                    "code": d.code,
                    "default_sla_hours": d.default_sla_hours,
                    "base_severity": d.base_severity,
                }
                for d in depts
            ]
        )

    @app.route("/api/ml-metrics", methods=["GET"])
    def ml_metrics():
        return jsonify(get_ml_metrics())

    @app.route("/api/transcribe", methods=["POST"])
    def transcribe_endpoint():
        """Proxy recorded WAV audio to ML service for Malayalam/English speech-to-text."""
        if not app.config.get("TESTING") and _is_rate_limited(f"transcribe:{request.remote_addr}", max_requests=20, window_sec=60):
            return jsonify({"error": "Too many transcription requests; please wait a moment."}), 429
        audio_file = request.files.get("audio")
        if not audio_file:
            return jsonify({"error": "Audio file is required"}), 400
        language = request.form.get("language", "auto")
        payload, status_code = transcribe_audio(audio_file.read(), audio_file.filename, language)
        return jsonify(payload), status_code

    @app.route("/api/uploads/<path:filename>", methods=["GET"])
    def serve_upload(filename):
        return send_from_directory(app.config["UPLOAD_DIR"], filename)

    # -------------------- Auth & Profile --------------------
    @app.route("/api/auth/register", methods=["POST"])
    def register():
        data = request.get_json(silent=True) or {}
        full_name = (data.get("full_name") or "").strip()
        phone = (data.get("phone") or "").strip()
        email = (data.get("email") or "").strip().lower()
        password = data.get("password") or ""
        if not full_name or not phone or not email or len(password) < 6:
            return jsonify({"error": "Name, phone, email, and password (min 6 chars) are required"}), 400
        if UserAccount.query.filter_by(email=email).first():
            return jsonify({"error": "An account with this email already exists"}), 409

        user = UserAccount(
            full_name=full_name,
            phone=phone,
            email=email,
            password_hash=generate_password_hash(password),
            role="citizen",
            preferred_language=data.get("preferred_language", "English"),
        )
        db.session.add(user)
        db.session.commit()
        return jsonify({"token": make_token(user), "user": serialize_user(user)}), 201

    @app.route("/api/auth/login", methods=["POST"])
    def login():
        data = request.get_json(silent=True) or {}
        email = (data.get("email") or "").strip().lower()
        password = data.get("password") or ""
        user = UserAccount.query.filter_by(email=email).first()
        if not user or not check_password_hash(user.password_hash, password):
            return jsonify({"error": "Invalid email or password"}), 401
        return jsonify({"token": make_token(user), "user": serialize_user(user)})

    @app.route("/api/auth/send-otp", methods=["POST"])
    def send_otp():
        data = request.get_json(silent=True) or {}
        email = (data.get("email") or "").strip().lower()
        if not email:
            return jsonify({"error": "Email is required"}), 400
        otp_code = "482910"
        _OTP_STORE[email] = otp_code
        return jsonify({"message": "OTP sent to registered email", "demo_otp": otp_code})

    @app.route("/api/auth/verify-otp", methods=["POST"])
    def verify_otp():
        data = request.get_json(silent=True) or {}
        email = (data.get("email") or "").strip().lower()
        otp = (data.get("otp") or "").strip()
        if not email or _OTP_STORE.get(email) != otp:
            return jsonify({"error": "Invalid or expired OTP"}), 401
        _OTP_STORE.pop(email, None)
        user = UserAccount.query.filter_by(email=email).first()
        if not user:
            user = UserAccount(
                full_name=data.get("full_name") or email.split("@")[0].title(),
                phone=data.get("phone") or "+91 98000 00000",
                email=email,
                password_hash=generate_password_hash(uuid.uuid4().hex),
                role="citizen",
            )
            db.session.add(user)
            db.session.commit()
        return jsonify({"token": make_token(user), "user": serialize_user(user)})

    @app.route("/api/auth/me", methods=["GET"])
    @require_auth()
    def me(user: UserAccount):
        return jsonify({"user": serialize_user(user)})

    @app.route("/api/auth/profile", methods=["PATCH"])
    @require_auth()
    def update_profile(user: UserAccount):
        data = request.get_json(silent=True) or {}
        if data.get("full_name"):
            user.full_name = str(data["full_name"]).strip()[:100]
        if data.get("preferred_language") in ("English", "Malayalam"):
            user.preferred_language = data["preferred_language"]
        db.session.commit()
        return jsonify({"user": serialize_user(user)})

    # -------------------- Phase 2.1: Intake & Classification --------------------
    @app.route("/api/complaints/preview", methods=["POST"])
    def preview_triage():
        """Live AI automated department routing preview."""
        if not app.config.get("TESTING") and _is_rate_limited(f"preview:{request.remote_addr}", max_requests=40, window_sec=60):
            return jsonify({"error": "Too many preview requests; please slow down."}), 429
        data = request.get_json(silent=True) or {}
        text = (data.get("text") or "").strip()
        clarification = (data.get("clarification") or "").strip()
        if len(text) < 5:
            return jsonify({"error": "Enter at least 5 characters for preview"}), 400

        conf_thresh = float(os.environ.get("CONFIDENCE_THRESHOLD", "0.25"))
        ml_res = classify_complaint(text, conf_thresh, clarification=clarification)
        dept = Department.query.filter_by(code=ml_res["department_code"]).first() or Department.query.first()

        lat = float(data.get("latitude", 8.6970))
        lng = float(data.get("longitude", 76.8150))
        s_val, s_band, matched_hazard = compute_severity(ml_res["translated_text"], dept.base_severity)
        pois = PoiLocation.query.all()
        loc_val, loc_reason = compute_location_risk(lat, lng, pois)
        weights = _active_weights()
        est_priority = compute_weighted_priority(s_val, 0.0, loc_val, 0.0, weights=weights)

        return jsonify(
            {
                "department_code": dept.code,
                "department_name": dept.name,
                "confidence": ml_res["confidence"],
                "margin": ml_res.get("margin", 0.0),
                "needs_review": ml_res["needs_review"],
                "review_reason": ml_res.get("review_reason"),
                "candidates": ml_res.get("candidates", []),
                "clarification_prompt": ml_res.get("clarification_prompt"),
                "clarification_options": ml_res.get("clarification_options", []),
                "followup_question": ml_res.get("followup_question"),
                "followup_options": ml_res.get("followup_options", []),
                "language_detected": ml_res["language_detected"],
                "was_translated": ml_res["was_translated"],
                "translated_text": ml_res["translated_text"],
                "preprocessed_text": ml_res.get("preprocessed_text", ""),
                "inference_ms": ml_res.get("inference_ms", 0.0),
                "severity_score": s_val,
                "severity_band": s_band,
                "matched_hazard": matched_hazard,
                "location_risk": loc_val,
                "location_reason": loc_reason or "Standard civic zone",
                "estimated_priority": est_priority,
            }
        )

    @app.route("/api/complaints", methods=["GET", "POST"])
    def complaints_collection():
        if request.method == "GET":
            needs_review = request.args.get("needs_review")
            query = Complaint.query.order_by(Complaint.created_at.desc())
            if needs_review == "true":
                query = query.filter(Complaint.needs_review.is_(True))
            return jsonify([serialize_complaint(c) for c in query.limit(100).all()])

        if request.content_type and "multipart/form-data" in request.content_type:
            raw_text = (request.form.get("text") or "").strip()
            clarification = (request.form.get("clarification") or "").strip()
            input_mode = request.form.get("input_mode", "text")
            lat_raw = request.form.get("latitude")
            lng_raw = request.form.get("longitude")
            ward = (request.form.get("ward") or "Ward 14").strip()[:50]
            files = request.files.getlist("photos")
        else:
            data = request.get_json(silent=True) or {}
            raw_text = (data.get("text") or "").strip()
            clarification = (data.get("clarification") or "").strip()
            input_mode = data.get("input_mode", "text")
            lat_raw = data.get("latitude")
            lng_raw = data.get("longitude")
            ward = (data.get("ward") or "Ward 14").strip()[:50]
            files = []

        clean_text = re.sub(r"<[^>]+>", " ", raw_text)
        clean_text = re.sub(r"\s+", " ", clean_text).strip()
        if len(clean_text) < 10 or len(clean_text) > 500:
            return jsonify({"error": "Complaint description must be between 10 and 500 characters"}), 400
        if input_mode not in ("text", "voice"):
            input_mode = "text"

        try:
            lat = float(lat_raw)
            lng = float(lng_raw)
        except (TypeError, ValueError):
            return jsonify({"error": "Valid GPS latitude and longitude are required"}), 400
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
            return jsonify({"error": "Latitude must be -90..90 and longitude -180..180"}), 400

        if len(files) > 3:
            return jsonify({"error": "Maximum 3 photos allowed"}), 400

        user = get_current_user()
        if not user:
            user = UserAccount.query.filter_by(role="citizen").first()
            if not user:
                return jsonify({"error": "No citizen account found"}), 400

        now = utcnow()
        conf_thresh = float(os.environ.get("CONFIDENCE_THRESHOLD", "0.25"))
        ml_res = classify_complaint(clean_text, conf_thresh, clarification=clarification)

        dept = Department.query.filter_by(code=ml_res["department_code"]).first() or Department.query.first()
        translated_en = ml_res["translated_text"]

        # Phase 2.2: Weighted Priority Scoring (S, D, L, A) -> P in [0, 100]
        s_val, _, _ = compute_severity(translated_en, dept.base_severity)
        dup_radius = float(os.environ.get("DUPLICATE_RADIUS_M", "100"))
        dup_thresh = float(os.environ.get("DUPLICATE_SIMILARITY_THRESHOLD", "0.55"))
        dup_cap = int(os.environ.get("DUPLICATE_MAX_CAP", "5"))
        nearby_candidates = []
        open_same_dept = Complaint.query.filter(
            Complaint.department_id == dept.department_id,
            Complaint.status != "Resolved",
        ).all()
        for existing in open_same_dept:
            if haversine_meters(lat, lng, existing.latitude, existing.longitude) <= dup_radius:
                nearby_candidates.append(
                    {"id": existing.complaint_id, "ticket_no": existing.ticket_no, "text": existing.description_en}
                )
        dup_matches = find_text_duplicates(translated_en, nearby_candidates, threshold=dup_thresh)
        dup_count = len(dup_matches)
        d_val = round(min(1.0, dup_count / max(dup_cap, 1)), 3)

        pois = PoiLocation.query.all()
        loc_val, _ = compute_location_risk(lat, lng, pois)
        a_val = 0.0
        weights = _active_weights()
        p_val = compute_weighted_priority(s_val, d_val, loc_val, a_val, weights=weights)

        year = now.year
        initial_status = "Submitted" if ml_res["needs_review"] else "Classified"

        # Insert with a unique temporary placeholder ticket_no, flush to obtain the DB-assigned
        # autoincrement complaint_id, then format SCC-YYYY-NNNN atomically (race-free).
        temp_ticket = f"TMP-{uuid.uuid4().hex[:14]}"
        comp = Complaint(
            ticket_no=temp_ticket,
            citizen_id=user.user_id,
            input_mode=input_mode,
            language_detected=ml_res["language_detected"],
            description_original=clean_text,
            description_en=translated_en,
            latitude=round(lat, 6),
            longitude=round(lng, 6),
            ward=ward,
            department_id=dept.department_id,
            confidence=ml_res["confidence"],
            needs_review=ml_res["needs_review"],
            severity_score=s_val,
            duplicate_count=dup_count,
            duplicate_score=d_val,
            location_risk=loc_val,
            age_score=a_val,
            priority_score=p_val,
            status=initial_status,
            created_at=now,
        )
        db.session.add(comp)
        db.session.flush()
        ticket_no = f"SCC-{year}-{122 + comp.complaint_id:04d}"
        while Complaint.query.filter_by(ticket_no=ticket_no).first():
            ticket_no = f"SCC-{year}-{122 + comp.complaint_id:04d}-{uuid.uuid4().hex[:3].upper()}"
        comp.ticket_no = ticket_no

        db.session.add(
            StatusHistory(
                complaint_id=comp.complaint_id,
                old_status=None,
                new_status="Submitted",
                changed_by=user.user_id,
                remark="Complaint received via Citizen Portal",
                changed_at=now,
            )
        )
        if not ml_res["needs_review"]:
            db.session.add(
                StatusHistory(
                    complaint_id=comp.complaint_id,
                    old_status="Submitted",
                    new_status="Classified",
                    changed_by=None,
                    remark=f"Auto-routed to {dept.name} (confidence {ml_res['confidence']:.2f})",
                    changed_at=now,
                )
            )
        else:
            db.session.add(
                StatusHistory(
                    complaint_id=comp.complaint_id,
                    old_status="Submitted",
                    new_status="Submitted",
                    changed_by=None,
                    remark="Low confidence prediction — routed to manual review",
                    changed_at=now,
                )
            )

        for file_storage in files:
            if not file_storage or not file_storage.filename:
                continue
            ext = file_storage.filename.rsplit(".", 1)[-1].lower() if "." in file_storage.filename else ""
            if ext not in ALLOWED_IMAGE_EXTS:
                db.session.rollback()
                return jsonify({"error": "Only JPEG and PNG attachments are supported"}), 400
            safe_name = f"{ticket_no}_{uuid.uuid4().hex[:8]}_{secure_filename(file_storage.filename)}"
            upload_root = Path(app.config["UPLOAD_DIR"])
            upload_root.mkdir(parents=True, exist_ok=True)
            save_path = upload_root / safe_name
            file_storage.save(str(save_path))
            db.session.add(
                ComplaintAttachment(
                    complaint_id=comp.complaint_id,
                    file_url=f"/api/uploads/{safe_name}",
                    media_type="image/png" if ext == "png" else "image/jpeg",
                    uploaded_at=now,
                )
            )

        db.session.commit()
        priority_queue.push_or_update(comp.complaint_id, comp.priority_score, comp.created_at)
        return jsonify(serialize_complaint(comp)), 201

    @app.route("/api/queue", methods=["GET"])
    def get_priority_queue():
        """Phase 2.2: Return open complaints ordered by the in-memory heapq Min-Heap."""
        search = (request.args.get("search") or "").strip().lower()
        ward = (request.args.get("ward") or "").strip()
        dept_filter = (request.args.get("department") or "").strip()
        severity = (request.args.get("severity") or "").strip()
        needs_review_only = request.args.get("needs_review", "false").lower() == "true"

        ranked_ids = priority_queue.ranked_ids()
        order_pos = {cid: idx for idx, cid in enumerate(ranked_ids)}

        query = Complaint.query.filter(Complaint.status != "Resolved")
        current_user = get_current_user()
        scoped_dept_code = None
        base_open_query = Complaint.query.filter(Complaint.status != "Resolved")
        if current_user and current_user.role == "officer" and current_user.department_id:
            query = query.filter(Complaint.department_id == current_user.department_id)
            base_open_query = base_open_query.filter(Complaint.department_id == current_user.department_id)
            scoped_dept = db.session.get(Department, current_user.department_id)
            scoped_dept_code = scoped_dept.code if scoped_dept else None
        if ward and ward != "All":
            query = query.filter(Complaint.ward == ward)
        if dept_filter and dept_filter != "All" and not scoped_dept_code:
            dept = Department.query.filter(
                (Department.code == dept_filter) | (Department.name == dept_filter)
            ).first()
            if dept:
                query = query.filter(Complaint.department_id == dept.department_id)
        if needs_review_only:
            query = query.filter(Complaint.needs_review.is_(True))

        rows = query.all()
        rows.sort(key=lambda c: (order_pos.get(c.complaint_id, 999999), -c.priority_score))

        items = []
        for comp in rows:
            item = serialize_complaint(comp)
            if severity and severity != "All":
                if item["severity_band"].lower() != severity.lower() and item["risk_band"].lower() != severity.lower():
                    continue
            if search:
                haystack = f"{item['ticket_no']} {item['description_en']} {item['department']} {item['ward']}".lower()
                if search not in haystack:
                    continue
            items.append(item)

        top = priority_queue.peek_top()
        top_ticket = None
        top_score = 0.0
        if scoped_dept_code and rows:
            top_ticket = rows[0].ticket_no
            top_score = round(float(rows[0].priority_score or 0.0), 2)
        elif not scoped_dept_code and top:
            top_comp = db.session.get(Complaint, top[0])
            top_ticket = top_comp.ticket_no if top_comp else None
            top_score = top[1]

        pw = PriorityWeight.query.filter_by(is_active=True).order_by(PriorityWeight.weight_id.desc()).first()
        all_open = base_open_query.all()
        wards = sorted({c.ward for c in all_open if c.ward})
        return jsonify(
            {
                "items": items,
                "scoped_department_code": scoped_dept_code,
                "weights": {
                    "version_label": pw.version_label if pw else "v2.4",
                    "w_severity": pw.w_severity if pw else 0.40,
                    "w_duplicate": pw.w_duplicate if pw else 0.25,
                    "w_location": pw.w_location if pw else 0.20,
                    "w_age": pw.w_age if pw else 0.15,
                },
                "summary": {
                    "open_count": len(all_open),
                    "queue_size": len(all_open) if scoped_dept_code else len(priority_queue),
                    "high_risk_count": sum(1 for c in all_open if c.priority_score >= 70.0),
                    "needs_review_count": sum(1 for c in all_open if c.needs_review),
                    "top_ticket_no": top_ticket,
                    "top_priority_score": top_score,
                },
                "wards": wards,
            }
        )

    @app.route("/api/complaints/<string:ticket_no>", methods=["GET"])
    def get_complaint(ticket_no: str):
        norm = ticket_no.strip().upper()
        comp = Complaint.query.filter_by(ticket_no=norm).first()
        if not comp:
            return jsonify({"error": f"Ticket {ticket_no} not found"}), 404
        return jsonify(serialize_complaint(comp))

    @app.route("/api/complaints/<string:ticket_no>/review", methods=["PATCH"])
    @require_auth(roles=("officer", "admin"))
    def manual_review_confirm(user: UserAccount, ticket_no: str):
        """Official confirms or reassigns department for low-confidence predictions."""
        comp = Complaint.query.filter_by(ticket_no=ticket_no.strip().upper()).first()
        if not comp:
            return jsonify({"error": "Ticket not found"}), 404
        if user.role == "officer" and user.department_id and comp.department_id != user.department_id:
            return jsonify({"error": "Officers can only review tickets assigned to their department"}), 403
        data = request.get_json(silent=True) or {}
        dept_code = (data.get("department_code") or "").strip().upper()
        dept = Department.query.filter_by(code=dept_code).first()
        if not dept:
            return jsonify({"error": "Valid department_code is required"}), 400

        old_status = comp.status
        comp.department_id = dept.department_id
        comp.needs_review = False
        comp.status = "Classified"

        # Recalculate priority score after department reassignment and update min-heap
        s_val, _, _ = compute_severity(comp.description_en, dept.base_severity)
        comp.severity_score = s_val
        comp.age_score = compute_age_score(comp.created_at, utcnow(), dept.default_sla_hours)
        comp.priority_score = compute_weighted_priority(
            comp.severity_score,
            comp.duplicate_score,
            comp.location_risk,
            comp.age_score,
            weights=_active_weights(),
        )
        priority_queue.push_or_update(comp.complaint_id, comp.priority_score, comp.created_at)

        db.session.add(
            StatusHistory(
                complaint_id=comp.complaint_id,
                old_status=old_status,
                new_status="Classified",
                changed_by=user.user_id,
                remark=f"Manual review confirmed: routed to {dept.name}",
                changed_at=utcnow(),
            )
        )
        db.session.commit()
        return jsonify(serialize_complaint(comp))

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)

"""SQLAlchemy ORM models for Phase 2.2: Intake, Classification, Priority Scoring & Min-Heap Queue."""
from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utcnow() -> datetime:
    """Return naive UTC datetime compatible with SQLite and PostgreSQL TIMESTAMP."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Department(db.Model):
    __tablename__ = "department"

    department_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    code = db.Column(db.String(10), unique=True, nullable=False)
    default_sla_hours = db.Column(db.Integer, nullable=False, default=48)
    base_severity = db.Column(db.String(10), nullable=False, default="Low")


class UserAccount(db.Model):
    __tablename__ = "user_account"

    user_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    full_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(15), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(10), nullable=False, default="citizen")
    department_id = db.Column(
        db.Integer,
        db.ForeignKey("department.department_id", ondelete="RESTRICT"),
        nullable=True,
    )
    preferred_language = db.Column(db.String(20), nullable=False, default="English")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    department = db.relationship("Department", foreign_keys=[department_id])


class PriorityWeight(db.Model):
    __tablename__ = "priority_weight"

    weight_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    version_label = db.Column(db.String(10), nullable=False, default="v2.4")
    w_severity = db.Column(db.Float, nullable=False, default=0.40)
    w_duplicate = db.Column(db.Float, nullable=False, default=0.25)
    w_location = db.Column(db.Float, nullable=False, default=0.20)
    w_age = db.Column(db.Float, nullable=False, default=0.15)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    updated_by = db.Column(
        db.Integer,
        db.ForeignKey("user_account.user_id", ondelete="RESTRICT"),
        nullable=True,
    )
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class PoiLocation(db.Model):
    __tablename__ = "poi_location"

    poi_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    osm_id = db.Column(db.BigInteger, unique=True, nullable=False)
    poi_type = db.Column(db.String(20), nullable=False)  # school / hospital
    name = db.Column(db.String(120), nullable=False)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    risk_weight = db.Column(db.Float, nullable=False, default=1.0)


class Complaint(db.Model):
    __tablename__ = "complaint"

    complaint_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    ticket_no = db.Column(db.String(20), unique=True, nullable=False)
    citizen_id = db.Column(
        db.Integer,
        db.ForeignKey("user_account.user_id", ondelete="RESTRICT"),
        nullable=False,
    )
    input_mode = db.Column(db.String(10), nullable=False, default="text")
    language_detected = db.Column(db.String(20), nullable=False, default="English")
    description_original = db.Column(db.Text, nullable=False)
    description_en = db.Column(db.Text, nullable=False)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    ward = db.Column(db.String(50), nullable=False, default="Ward 14")
    department_id = db.Column(
        db.Integer,
        db.ForeignKey("department.department_id", ondelete="RESTRICT"),
        nullable=False,
    )
    confidence = db.Column(db.Float, nullable=False, default=0.0)
    needs_review = db.Column(db.Boolean, nullable=False, default=False)
    severity_score = db.Column(db.Float, nullable=False, default=0.3)
    duplicate_count = db.Column(db.Integer, nullable=False, default=0)
    duplicate_score = db.Column(db.Float, nullable=False, default=0.0)
    location_risk = db.Column(db.Float, nullable=False, default=0.0)
    age_score = db.Column(db.Float, nullable=False, default=0.0)
    priority_score = db.Column(db.Float, nullable=False, default=0.0)
    status = db.Column(db.String(15), nullable=False, default="Submitted")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    citizen = db.relationship("UserAccount", foreign_keys=[citizen_id])
    department = db.relationship("Department", foreign_keys=[department_id])


class StatusHistory(db.Model):
    __tablename__ = "status_history"

    history_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    complaint_id = db.Column(
        db.Integer,
        db.ForeignKey("complaint.complaint_id", ondelete="CASCADE"),
        nullable=False,
    )
    old_status = db.Column(db.String(15), nullable=True)
    new_status = db.Column(db.String(15), nullable=False)
    changed_by = db.Column(
        db.Integer,
        db.ForeignKey("user_account.user_id", ondelete="RESTRICT"),
        nullable=True,
    )
    remark = db.Column(db.String(255), nullable=True)
    changed_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class ComplaintAttachment(db.Model):
    __tablename__ = "complaint_attachment"

    attachment_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    complaint_id = db.Column(
        db.Integer,
        db.ForeignKey("complaint.complaint_id", ondelete="CASCADE"),
        nullable=False,
    )
    file_url = db.Column(db.String(255), nullable=False)
    media_type = db.Column(db.String(20), nullable=False)
    uploaded_at = db.Column(db.DateTime, nullable=False, default=utcnow)

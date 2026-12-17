"""Phase 2.1 database seeding: 5 departments, demo accounts, and sample intake complaints."""
from datetime import timedelta
from werkzeug.security import generate_password_hash

from models import Complaint, Department, StatusHistory, UserAccount, db, utcnow


def seed_database(app) -> None:
    """Populate reference departments, demo accounts, and initial intake samples if empty."""
    with app.app_context():
        if Department.query.count() > 0:
            return

        depts = [
            Department(name="Roads (PWD)", code="PWD", default_sla_hours=48, base_severity="Medium"),
            Department(name="Water Supply Board", code="WSB", default_sla_hours=36, base_severity="Medium"),
            Department(name="Garbage (Municipal Corporation)", code="GMC", default_sla_hours=48, base_severity="Low"),
            Department(name="Electricity Board", code="ELB", default_sla_hours=24, base_severity="High"),
            Department(name="Sewage Authority", code="SWA", default_sla_hours=36, base_severity="Medium"),
        ]
        db.session.add_all(depts)
        db.session.flush()
        dept_by_code = {d.code: d for d in depts}

        citizen = UserAccount(
            full_name="Abdul Hadi Hashim",
            phone="+91 98123 45421",
            email="citizen@civic.local",
            password_hash=generate_password_hash("citizen123"),
            role="citizen",
            preferred_language="English",
        )
        officer = UserAccount(
            full_name="Roads Officer, PWD",
            phone="+91 98470 22001",
            email="officer.roads@civic.local",
            password_hash=generate_password_hash("officer123"),
            role="officer",
            department_id=dept_by_code["PWD"].department_id,
        )
        admin = UserAccount(
            full_name="M. K. Rao (Admin)",
            phone="+91 98470 11001",
            email="admin@civic.local",
            password_hash=generate_password_hash("admin123"),
            role="admin",
        )
        db.session.add_all([citizen, officer, admin])
        db.session.flush()

        now = utcnow()
        samples = [
            ("SCC-2026-0123", "PWD", "Large pothole near the school gate, causing accidents.", "Malayalam", 0.92, False, "Classified", 2),
            ("SCC-2026-0124", "ELB", "Exposed live wire hanging low near primary school.", "English", 0.95, False, "Classified", 1),
            ("SCC-2026-0125", "PWD", "Urgent issue near junction causing daily trouble.", "English", 0.52, True, "Submitted", 0),
        ]
        for ticket_no, code, desc, lang, conf, review, status, hrs_ago in samples:
            created_at = now - timedelta(hours=hrs_ago)
            comp = Complaint(
                ticket_no=ticket_no,
                citizen_id=citizen.user_id,
                input_mode="text",
                language_detected=lang,
                description_original=desc,
                description_en=desc,
                latitude=8.6970,
                longitude=76.8150,
                ward="Ward 14",
                department_id=dept_by_code[code].department_id,
                confidence=conf,
                needs_review=review,
                status=status,
                created_at=created_at,
            )
            db.session.add(comp)
            db.session.flush()
            db.session.add(
                StatusHistory(
                    complaint_id=comp.complaint_id,
                    old_status=None,
                    new_status="Submitted",
                    changed_by=citizen.user_id,
                    remark="Complaint received via Citizen Portal",
                    changed_at=created_at,
                )
            )
            if not review:
                db.session.add(
                    StatusHistory(
                        complaint_id=comp.complaint_id,
                        old_status="Submitted",
                        new_status="Classified",
                        changed_by=None,
                        remark=f"Auto-routed to {dept_by_code[code].name} (confidence {conf:.2f})",
                        changed_at=created_at,
                    )
                )

        db.session.commit()

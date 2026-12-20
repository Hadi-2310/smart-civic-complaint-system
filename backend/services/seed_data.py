"""Phase 2.2 database seeding: 5 departments, OSM POIs, priority weights, demo accounts, and scored tickets."""
from datetime import timedelta
from werkzeug.security import generate_password_hash

from models import (
    Complaint,
    Department,
    PoiLocation,
    PriorityWeight,
    StatusHistory,
    UserAccount,
    db,
    utcnow,
)
from services.priority_engine import (
    compute_age_score,
    compute_location_risk,
    compute_severity,
    compute_weighted_priority,
    priority_queue,
)


def seed_database(app) -> None:
    """Populate reference data, OSM POIs, weights, demo accounts, and rebuild the min-heap."""
    with app.app_context():
        if Department.query.count() > 0:
            open_tickets = Complaint.query.filter(Complaint.status != "Resolved").all()
            priority_queue.rebuild(open_tickets)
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

        # Seed default Priority Weights (Table 3.1 / Table 4.9)
        pw = PriorityWeight(
            version_label="v2.4",
            w_severity=0.40,
            w_duplicate=0.25,
            w_location=0.20,
            w_age=0.15,
            is_active=True,
            updated_by=admin.user_id,
        )
        db.session.add(pw)

        # Seed OSM School & Hospital POIs (Attingal / Thiruvananthapuram)
        pois = [
            PoiLocation(osm_id=100101, poi_type="school", name="St. Mary's Govt Higher Secondary School", latitude=8.6972, longitude=76.8152, risk_weight=1.0),
            PoiLocation(osm_id=100102, poi_type="hospital", name="Taluk Headquarters Hospital Attingal", latitude=8.6948, longitude=76.8178, risk_weight=1.0),
            PoiLocation(osm_id=100103, poi_type="school", name="College of Engineering Attingal", latitude=8.6915, longitude=76.8124, risk_weight=0.95),
            PoiLocation(osm_id=100104, poi_type="hospital", name="Primary Health Centre Ward 14", latitude=8.7005, longitude=76.8205, risk_weight=0.95),
            PoiLocation(osm_id=100105, poi_type="school", name="Town LPS Primary School", latitude=8.6989, longitude=76.8130, risk_weight=1.0),
        ]
        db.session.add_all(pois)
        db.session.flush()

        now = utcnow()
        samples = [
            ("SCC-2026-0123", "PWD", "Large pothole near the school gate, causing accidents.", "Malayalam", 8.6970, 76.8150, "Ward 14", 0.92, False, "Classified", 28, 3),
            ("SCC-2026-0124", "ELB", "Exposed live wire sparking near Town school.", "English", 8.6988, 76.8131, "Ward 14", 0.95, False, "Classified", 12, 2),
            ("SCC-2026-0125", "WSB", "Main drinking water pipeline burst near Taluk hospital.", "English", 8.6949, 76.8175, "Ward Central", 0.91, False, "Classified", 20, 1),
            ("SCC-2026-0126", "GMC", "Uncollected market dump overflowing waste bin near bus stand.", "English", 8.6960, 76.8192, "Ward 7", 0.88, False, "Classified", 15, 1),
            ("SCC-2026-0127", "SWA", "Manhole drain blocked along residential street.", "English", 8.6922, 76.8218, "Ward 9", 0.86, False, "Classified", 4, 0),
            ("SCC-2026-0128", "PWD", "Urgent issue near junction causing daily trouble.", "English", 8.6965, 76.8145, "Ward 14", 0.52, True, "Submitted", 2, 0),
        ]

        created_list = []
        for ticket_no, code, desc, lang, lat, lng, ward, conf, review, status, hrs_ago, dup_cnt in samples:
            dept = dept_by_code[code]
            created_at = now - timedelta(hours=hrs_ago)
            s_val, _, _ = compute_severity(desc, dept.base_severity)
            d_val = round(min(1.0, dup_cnt / 5.0), 3)
            loc_val, _ = compute_location_risk(lat, lng, pois)
            a_val = compute_age_score(created_at, now, dept.default_sla_hours)
            p_val = compute_weighted_priority(s_val, d_val, loc_val, a_val)

            comp = Complaint(
                ticket_no=ticket_no,
                citizen_id=citizen.user_id,
                input_mode="text",
                language_detected=lang,
                description_original=desc,
                description_en=desc,
                latitude=lat,
                longitude=lng,
                ward=ward,
                department_id=dept.department_id,
                confidence=conf,
                needs_review=review,
                severity_score=s_val,
                duplicate_count=dup_cnt,
                duplicate_score=d_val,
                location_risk=loc_val,
                age_score=a_val,
                priority_score=p_val,
                status=status,
                created_at=created_at,
            )
            db.session.add(comp)
            db.session.flush()
            created_list.append(comp)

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
                        remark=f"Auto-routed to {dept.name} (priority {p_val}/100)",
                        changed_at=created_at,
                    )
                )

        db.session.commit()
        priority_queue.rebuild(created_list)

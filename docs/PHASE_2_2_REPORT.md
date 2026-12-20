# Phase 2.2 Technical & Evaluation Report (Module 3)

**Scope:** Hybrid Duplicate Detection, Weighted Priority Scoring (`S / D / L / A`), OSM Location Risk, Life-Safety Floor, Min-Heap Queue, and Department-Scoped Officer Access.

---

## 1. Architecture & Scoring Pipeline

```text
Classified Complaint (description_en, department_id, lat, lng, created_at)
   ├─ Severity (S ∈ [0,1]): Rule-based hazard lexicon (`HIGH_HAZARD_PHRASES` incl. `snapped` / `MEDIUM_HAZARD_PHRASES`) → dept `base_severity` fallback
   ├─ Duplicate Density (D ∈ [0,1]): Nearby open complaints (same dept, ≤ 100 m Haversine) → `POST /similarity` (`max(TF-IDF, ONNX MiniLM)` cosine ≥ 0.55) → `min(1, count / 5)`
   ├─ Location Risk (L ∈ [0,1]): Haversine proximity to seeded OSM school/hospital POIs (`5` Attingal POIs)
   ├─ Complaint Age (A ∈ [0,1]): `min(1, elapsed_hours / default_sla_hours)`
   ├─ Weighted Priority (P ∈ [0,100]): `P = 100 × (0.40·S + 0.25·D + 0.20·L + 0.15·A)`
   │    └─ Life-Safety Floor: `if S ≥ 0.95 → P = max(P, 70.0)` (`High risk`)
   └─ Thread-Safe Min-Heap Queue (`heapq`, versioned lazy deletion): keyed by `(100 - P, created_ts, complaint_id)`
```

### Risk Bands
| Priority Score (`P`) | Band |
| --- | --- |
| `≥ 70.0` | **High risk** |
| `50.0 – 69.99` | **Routine** |
| `< 50.0` | **Normal** |

---

## 2. Database Schema Status (SQLite — 7 of 10 Report Tables Active)
- Phase 2.1 tables: `department`, `user_account`, `complaint`, `status_history`, `complaint_attachment`
- Phase 2.2 tables added: `poi_location`, `priority_weight` (`v2.4` active defaults: `0.40 / 0.25 / 0.20 / 0.15`)
- Extended `complaint` with `severity_score`, `duplicate_count`, `duplicate_score`, `location_risk`, `age_score`, and `priority_score`.

---

## 3. REST API Endpoints Added / Updated

| Method & Path | Purpose | Access |
| --- | --- | --- |
| `POST /similarity` (`ml_service:5001`) | Hybrid TF-IDF + MiniLM cosine similarity for duplicate detection | Internal |
| `GET /api/pois` | List seeded school/hospital POIs | Public |
| `GET /api/queue` | Ranked open complaints from Min-Heap (`search`, `ward`, `department`, `severity`, `needs_review`) | Public/Admin global; **Officer scoped to own `department_id`** |
| `PATCH /api/complaints/<ticket_no>/review` | Confirm/reassign low-confidence ticket & recalculate priority/heap | **Officer (own dept only, `403` cross-dept) / Admin** |
| `POST /api/complaints/preview` | Adds live `severity_score`, `location_risk`, `location_reason`, and `estimated_priority` | Public |

---

## 4. Targeted Improvements Applied (Post-Review Hardening)
1. **Server-side officer department scoping:** `GET /api/queue` scopes results, `summary`, and `top_ticket_no` to `current_user.department_id` when `role == "officer"`. `PATCH /api/complaints/<ticket_no>/review` returns `403` if an officer attempts to review another department's ticket.
2. **Life-safety priority floor & `"snapped"` phrase:** Added `"snapped"` to `HIGH_HAZARD_PHRASES` and enforced `safety_floor = 70.0` in `compute_weighted_priority` for `S >= 0.95`, ensuring fresh critical hazards far from schools/hospitals immediately enter the `High risk` band.
3. **Manual Review UI cleanup:** Restricted the department selector and `Confirm` button in `ManualReviewQueue.jsx` strictly to `needs_review` rows.

---

## 5. Verification
- Backend suite (`backend/test_phase2_1.py` + `backend/test_phase2_2.py`): covers validation, uploads, cross-dept `403`, scoped `/api/queue`, Min-Heap lazy deletion, hazard lexicon (`snapped`), life-safety floor (`70.0`), and duplicate score boost.
- Frontend production build: `npm run build` (`vite build`).

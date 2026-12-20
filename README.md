# Smart Civic Complaint Prioritization and Response Monitoring System

A decoupled, three-tier open-source civic grievance redressal platform built in structured **Phase II** milestones matching the Phase I Design Report.

## Documentation & Worklog
- [Phase II Process & Engineering Worklog](docs/PHASE_WORKLOG.md) *(updated after every phase and fix)*
- [Phase 2.1 Technical & Evaluation Report](docs/PHASE_2_1_REPORT.md)

## Phase II Roadmap

- **Phase 2.1 — Intake, Preprocessing & Classification (Modules 1 & 2)** *(Completed & Verified)*
  - Isolated Python ML service (`ml_service/`): Language detection & Malayalam→English translation, NLTK preprocessing (tokenization, stopword removal, lemmatization), Hybrid local ONNX sentence embeddings (`paraphrase-multilingual-MiniLM-L12-v2`) + TF-IDF + cost-sensitive Linear SVM classification, ambiguity/clarification routing (`needs_review`), WAV speech-to-text (`/transcribe`), and 80:20 + 5-fold CV evaluation (`96.51%` 5-fold CV macro-F1, `90.62%` test accuracy).
  - Intake Backend (`backend/`): Complaint intake REST API, client/server validation (10–500 chars, GPS coordinates, JPEG/PNG evidence), citizen auth/OTP/profile, official manual review confirmation, and instant `SCC-YYYY-NNNN` Ticket ID issuance.
  - Citizen Intake & Review UI (`frontend/`): Mobile-first submission form with auto-language detection, `Auto (Ml / En)` / `Malayalam` / `English` voice input, live AI triage preview, interactive OpenStreetMap GPS pin placement, photo attachments, ticket lookup, and ML evaluation/manual review dashboard.
- **Phase 2.2 — Priority Scoring & Min-Heap Queue (Module 3)** *(Next)*
  - Rule-based hazard lexicon (`S`), duplicate detection (`D` via haversine + TF-IDF similarity), OSM school/hospital location risk (`L`), complaint age (`A`), weighted `0–100` scoring, and `heapq` Min-Heap Priority Queue.
- **Phase 2.3 — SLA Monitoring, Escalation & PostgreSQL Schema (Module 4)** *(Planned)*
  - Full 10-table PostgreSQL DDL & ORM, `APScheduler` hourly SLA breach monitor, one-time boost & senior official escalation, email notifications, and Admin Weights & SLA Rules UI.
- **Phase 2.4 — DBSCAN Hotspot Clustering, Dashboards & PaaS Deployment (Modules 5 & 6)** *(Planned)*
  - 15-minute haversine DBSCAN clustering, Leaflet Hotspot Map, Officer Ranked Priority Queue dashboard, Citizen Tracking timeline & escalation, CSV export, and Docker/PaaS deployment.

## Running Current Phase Locally

Run [start-dev.ps1](start-dev.ps1) in PowerShell or start each tier individually:
1. `ml_service` (port `5001`): `cd ml_service; .\.venv\Scripts\python.exe app.py`
2. `backend` (port `5000`): `cd backend; .\.venv\Scripts\python.exe app.py`
3. `frontend` (port `5173`): `cd frontend; npm run dev`

### Demo Accounts
- **Citizen:** `citizen@civic.local` / `citizen123`
- **Officer (Roads - PWD):** `officer.roads@civic.local` / `officer123`
- **Admin:** `admin@civic.local` / `admin123`

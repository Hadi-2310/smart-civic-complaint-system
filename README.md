# Smart Civic Complaint Prioritization and Response Monitoring System

A decoupled, three-tier open-source civic grievance redressal platform built in structured **Phase II** milestones matching the Phase I Design Report.

> Note: An early end-to-end prototype is preserved on the [`backup/full-prototype`](../../tree/backup/full-prototype) branch.

## Phase II Roadmap

- **Phase 2.1 — Intake, Preprocessing & Classification (Modules 1 & 2)** *(In Progress)*
  - Isolated Python ML service (`ml_service/`): Language detection & Malayalam→English translation, NLTK preprocessing (tokenization, stopword removal, lemmatization), TF-IDF vectorization, cost-sensitive Linear SVM classification, confidence-margin routing (`needs_review`), and 80:20 + 5-fold CV + Malayalam test set evaluation.
  - Intake Backend (`backend/`): Complaint intake REST API, client/server validation (10–500 chars, GPS coordinates, JPEG/PNG evidence), citizen auth/profile, and instant `SCC-YYYY-NNNN` Ticket ID issuance.
  - Citizen Intake UI (`frontend/`): Mobile-first submission form with auto-language banner, Web Speech API voice input, live AI triage preview, interactive OpenStreetMap GPS pin placement, and photo attachments.
- **Phase 2.2 — Priority Scoring & Min-Heap Queue (Module 3)** *(Planned)*
  - Rule-based hazard lexicon (`S`), duplicate detection (`D` via haversine + TF-IDF similarity), OSM school/hospital location risk (`L`), complaint age (`A`), weighted `0–100` scoring, and `heapq` Min-Heap Priority Queue.
- **Phase 2.3 — SLA Monitoring, Escalation & PostgreSQL Schema (Module 4)** *(Planned)*
  - Full 10-table PostgreSQL DDL & ORM, `APScheduler` hourly SLA breach monitor, one-time boost & senior official escalation, email notifications, and Admin Weights & SLA Rules UI.
- **Phase 2.4 — DBSCAN Hotspot Clustering, Dashboards & PaaS Deployment (Modules 5 & 6)** *(Planned)*
  - 15-minute haversine DBSCAN clustering, Leaflet Hotspot Map, Officer Ranked Priority Queue dashboard, Citizen Tracking timeline & escalation, CSV export, and Docker/PaaS deployment.

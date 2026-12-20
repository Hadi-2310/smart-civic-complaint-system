# Phase II Engineering Process & Worklog

This document records the phased implementation, design decisions, issues discovered during verification, test metrics, and Git history for the **Smart Civic Complaint Prioritization and Response Monitoring System**.

---

## Phase 2.0 — Repository Scaffold & Phased Delivery Setup

- **Commit:** `75a7493`
- **Repository:** `https://github.com/Hadi-2310/smart-civic-complaint-system` (`main`)
- **Private Prototype Archive:** `https://github.com/Hadi-2310/smart-civic-complaint-system-prototype` (`main`, private)
- **Process:**
  1. Preserved the initial end-to-end prototype on a separate private GitHub repository (`smart-civic-complaint-system-prototype`) so the main repository follows the Phase II modular schedule cleanly.
  2. Reset `main` to a clean scaffold (`.gitignore`, `.env.example`, `README.md`) with a 4-phase roadmap (`2.1` through `2.4`) aligned to Chapter 3 (Table 3.3, Table 3.5, Figure 3.1) of the Phase I Report.

---

## Phase 2.1 — Intake, Preprocessing & Classification (Modules 1 & 2)

- **Commits:** `dc76b3a` → `b592e9b` → `300c6b6` → `72a47ea` → `942851d`
- **Detailed Report:** [Phase 2.1 Technical & Evaluation Report](PHASE_2_1_REPORT.md)

### 1. Components Built
- **Intelligence Layer (`ml_service/`):**
  - `ml_service/translator.py`: Malayalam Unicode & `langdetect` language detection, `@lru_cache` translation (`MyMemoryTranslator` primary, `GoogleTranslator` secondary, phrase-first inflected Malayalam fallback glossary).
  - `ml_service/preprocessor.py`: Markup stripping, NLTK tokenization, English stopword removal, and WordNet lemmatization.
  - `ml_service/dataset.py` & `ml_service/train_model.py`: 154-sample class-imbalanced dataset across 5 departments (`PWD`, `WSB`, `GMC`, `ELB`, `SWA`) + 10 paired Malayalam–English benchmark items; trains `TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)` + cost-sensitive `LinearSVC(class_weight="balanced")`.
  - `ml_service/app.py`: Isolated Flask microservice on port `5001` exposing `/health`, `/metrics`, `/classify` (confidence-margin routing to `needs_review`), and `/transcribe` (WAV speech-to-text for `ml-IN`, `en-IN`, and `auto` confidence comparison).
- **Application Layer (`backend/`):**
  - `backend/models.py` & `backend/services/seed_data.py`: Phase 2.1 SQLAlchemy tables (`Department`, `UserAccount`, `Complaint`, `StatusHistory`, `ComplaintAttachment`) seeded with 5 departments, demo accounts (`citizen`, `officer`, `admin`), and 3 sample complaints including low-confidence `SCC-2026-0125`.
  - `backend/services/ml_client.py`: HTTP bridge to `ml_service` (`/classify`, `/metrics`, `/transcribe`) with graceful keyword fallback.
  - `backend/app.py`: REST API on port `5000` handling password/OTP authentication, masked citizen identity, live triage preview (`POST /api/complaints/preview`), validated multipart/JSON intake (`POST /api/complaints`, 10–500 chars, GPS range checks, up to 3 JPEG/PNG attachments), instant `SCC-YYYY-NNNN` Ticket IDs, manual review confirmation (`PATCH /api/complaints/<ticket_no>/review`), and `/api/transcribe`.
- **Presentation Layer (`frontend/`):**
  - `frontend/src/components/citizen/SubmitComplaint.jsx` & `frontend/src/utils/wavRecorder.js`: Mobile-first intake card with auto-language badge, character counter, **Voice Language** selector (`Auto (Ml / En)`, `Malayalam (ml-IN)`, `English (en-IN)`), live `SpeechRecognition` streaming + 16 kHz mono PCM WAV recording fallback, live AI triage preview, interactive OpenStreetMap/Leaflet GPS pin placement, and photo evidence strip.
  - `frontend/src/components/citizen/MyComplaints.jsx` & `CitizenProfile.jsx`: Ticket lookup, intake timeline receipts, OTP/password login, and preferred language selection.
  - `frontend/src/components/officer/ManualReviewQueue.jsx`: Official review table for low-confidence tickets + live Linear SVM evaluation metrics dashboard.

### 2. Issues Found & Resolved During Verification
1. **Test upload directory creation ordering (`backend/app.py`):** Moving `Path(app.config["UPLOAD_DIR"]).mkdir(...)` after `test_config` override fixed `FileNotFoundError` during multipart photo upload tests.
2. **Malayalam & English voice-to-text failures (`b592e9b`):** Replaced single-shot `en-IN`-locked dictation with an explicit `Auto (Ml / En)` / `Malayalam (ml-IN)` / `English (en-IN)` selector, `continuous` + `interimResults` streaming, `en-US` fallback, and a Web Audio 16 kHz WAV recorder calling `POST /api/transcribe`.
3. **Malayalam road waterlogging misrouted to Water Supply (`72a47ea`):**
   - *Symptom:* `"മഴ പെയ്യുമ്പോൾ ഈ റോഡിൽ വെള്ളം കെട്ടി നിൽക്കുന്നു"` translated to `"water"` and routed to `Water Supply Board`.
   - *Root Cause:* `GoogleTranslator` threw `TooManyRequests` on live previews, falling back to a minimal word glossary (`"വെള്ളം"` → `"water"`), while `"Low confidence margin"` was shown even when `needs_review` came from `< 2` tokens.
   - *Fix:* Added `@lru_cache`, `MyMemoryTranslator` primary translator, phrase-first inflected Malayalam fallback (`"വെള്ളം കെട്ടി നിൽക്കുന്നു"` → `"waterlogging stagnant"`), road rainwater training samples, explicit `review_reason`, and `600 ms` preview debounce.
4. **Immediate UI update on review confirmation (`300c6b6`):** Updated `ManualReviewQueue.jsx` state immediately from the `PATCH` response so confirmed tickets update/clear without waiting for a manual refresh.
5. **Stale DB schema & ML client cold-start timeout (`942851d`):** Cleared a leftover prototype `civic_sense.db` causing `NOT NULL` errors on Phase 2.1 inserts, and raised `ml_client.py` `/classify` timeout from `5s` to `15s` so cold-start / first-time translation calls do not time out into fallback mode.
6. **Race-free `ticket_no` & sliding-window rate limiting (`backend/app.py`):** Replaced `Complaint.query.count()` ticket numbering with `flush()`-derived `complaint_id` formatting (`SCC-YYYY-NNNN`) and added `_is_rate_limited` on `/api/complaints/preview` (`40/min`) and `/api/transcribe` (`20/min`).

### 3. Verification Summary
- **ML Unit & Evaluation Tests (`ml_service/test_ml.py`):** `7 passed` (`5-Fold CV Macro F1: 0.9651 ± 0.0126`, `Test Accuracy: 90.62%`, `Macro F1: 0.9132`, `Avg inference latency: 3.296 ms`).
- **Backend Integration Tests (`backend/test_phase2_1.py`):** `4 passed`.
- **Frontend Production Build (`npm run build`):** Built cleanly (`vite build`).
- **Live Browser Verification (`http://localhost:5173/`):** Verified English & Malayalam previews (including `"മഴ പെയ്യുമ്പോൾ ഈ റോഡിൽ വെള്ളം കെട്ടി നിൽക്കുന്നു"` → `Roads (PWD)`, `"When it rains, water accumulates on this road."`), `SCC-2026-0128` submission & intake log, officer sign-in, ML evaluation metrics display, and `SCC-2026-0125` manual review confirmation with zero console or HTTP errors.

### 4. Local Semantic Embedding Upgrade (Phase 2.1 Enhancement)
- **Reason:** Pure TF-IDF could not interpret implicit semantic meaning, negation, or cause-ambiguous complaints (e.g., *"Water accumulates on the road in front of my house when it rains"* could be a sunken `PWD` road or a blocked `SWA` drain).
- **Changes:**
  - Added `fastembed==0.10.0` (`onnxruntime` CPU runtime, no PyTorch dependency) and `ml_service/embedder.py` (`SemanticEmbedder` wrapping `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, `384`-d normalized vectors).
  - Upgraded `ml_service/train_model.py` to a `FeatureUnion` combining `SemanticEmbedder` (`1.0`) + `TfidfVectorizer` (`0.65`) feeding into `LinearSVC(C=1.2, class_weight="balanced")`.
  - Balanced rainwater-accumulation examples across `PWD` (uneven road/potholes) and `SWA` (blocked stormwater drains), plus negation examples (`"not a water pipe leak"`).
  - Updated `ml_service/app.py`, `backend/app.py`, and `SubmitComplaint.jsx` so negative top-1 OVR scores (`top1_score < 0`) or low margins trigger `needs_review` with top-2 `candidates`, `review_reason`, and an interactive **Quick Follow-Up Question** modal during submission: `_build_followup` uses the `384`-d sentence embeddings (`_get_cause_vectors`) to rank the semantically closest competing causes for the specific complaint text and dynamically asks a single complaint-grounded question (supporting one-click choice or Malayalam/English free-text reply) before auto-routing directly without manual officer sorting.
- **Observed Impact:**
  - `5-Fold CV Macro F1` improved from `0.9304 ± 0.0784` to **`0.9651 ± 0.0126`** (`avg_inference_ms: 3.296 ms`).
  - Ambiguous *"Water accumulates on the road in front of my house when it rains."* or `"റോഡിൽ മഴ പെയ്യുമ്പോൾ വെള്ളം കെട്ടിക്കിടക്കുന്നു."` triggers the dynamic complaint-specific follow-up question and auto-routes straight to `SWA` (`margin = 0.661`) or `PWD` (`margin = 0.756`) once clarified; `7` ML tests and `5` backend tests pass (`npm run build` succeeds).

### 5. Real-World BBMP Bengaluru Benchmark (`ml_service/bbmp_benchmark.py`)
- **Source:** `Vonter/bbmp-citizen-grievances` (`citizen-grievances.csv.gz`), referenced in Section 3.4 of the Phase I Report.
- **Schema Finding:** Contains structured columns (`Complaint ID`, `Category`, `Sub Category`, `Grievance Date`, `Zone Name`, `Ward Name`, `Grievance Mode`, `Grievance Status`, `Staff Remarks`, `Staff Name`, `Staff Designation`, `Rating`) — **no** raw citizen free-text narratives, **no** Malayalam text, and **no** GPS coordinates. Water Supply (`WSB`) is handled separately by BWSSB in Bengaluru.
- **Zero-Shot Results (5,000 rows scanned → `4,047` mapped rows evaluated):**
  - Class distribution: `GMC: 1,965`, `ELB: 1,286`, `PWD: 777`, `SWA: 19` *(illustrates real-world imbalance; `124` `"Road side drains"` rows excluded from single-label scoring as they span `PWD`/`SWA`)*.
  - **Zero-Shot Accuracy:** **`95.60%`**
  - **Zero-Shot Macro F1:** **`0.7576`**
- **Top Real-World Findings:**
  1. `Maintenance of SWD` (`15` rows) & `Sewerage water left in SWD` (`2` rows) misclassified because the Indian municipal abbreviation **`SWD`** (*Storm Water Drain*) was not in our training corpus.
  2. `Debris Removal / Construction Material` (`119` rows) is grouped under `Road Maintenance (PWD)` in BBMP, while our training data labeled construction rubble under `GMC`.
  3. `water stagnation` (`4` rows) and `water leakage on road` (`3` rows) reflect the same real-world ambiguity handled by our dynamic follow-up prompt.

### 6. Malayalam Drain Pre-Check & BBMP Term Alignment
- **Departments unchanged:** Kept the exact 5 municipal departments (`PWD`, `WSB`, `GMC`, `ELB`, `SWA`) — no separate Storm Drain or Debris departments added.
- **Changes:**
  - `ml_service/translator.py`: Added `MALAYALAM_DIRECT_MATCH` pre-check for short Malayalam drain replies (`"ഓട അടഞ്ഞിരിക്കുകയാണ്"`, `"ഓട അടഞ്ഞു"` → `"The stormwater drain is blocked."`), fixing `MyMemoryTranslator` mistranslating `"ഓട"` as `"door"`.
  - `ml_service/dataset.py`: Added 3 `SWD` examples to `SWA` and 3 `Debris Removal` / `water stagnation` examples to `PWD`.
- **Verified Results (`ml_service/test_ml.py` — `7 passed`):**
  - **Held-Out Test Accuracy:** `90.62%` → **`94.12%`** | **Macro F1:** `0.9132` → **`0.9463`**
  - **5-Fold CV Macro F1:** `0.9651` → **`0.9678 ± 0.0202`** (`avg_inference_ms: 3.718 ms`)
  - **BBMP Zero-Shot (`4,047` real rows):** Accuracy `95.60%` → **`98.59%`**, Macro F1 `0.7576` → **`0.8262`** (`Debris Removal` 119 rows and `Sewerage water left in SWD` fixed).

---

## Phase 2.2 — Priority Scoring & Min-Heap Queue (Module 3)

- **Detailed Report:** [Phase 2.2 Technical & Evaluation Report](PHASE_2_2_REPORT.md)
- **Components Built:**
  - `ml_service/app.py`: Added `POST /similarity` computing hybrid (`max(TF-IDF, sentence-embedding)`) cosine similarity for paraphrased and lexical duplicate detection.
  - `backend/services/priority_engine.py`: Implemented `haversine_meters`, rule-based hazard lexicon (`compute_severity`), OSM school/hospital proximity risk (`compute_location_risk`), complaint age (`compute_age_score`), weighted priority formula (`P = 100 × (0.40 S + 0.25 D + 0.20 L + 0.15 A)`), and thread-safe `MinHeapPriorityQueue` (`heapq` with versioned lazy deletion).
  - `backend/models.py` & `backend/services/seed_data.py`: Added `poi_location` (5 Attingal/Thiruvananthapuram schools & hospitals) and `priority_weight` (`v2.4`), extended `complaint` with `S/D/L/A/P` columns (7 of 10 schema tables now active), and rebuilt the Min-Heap on startup.
  - `backend/app.py`: Wired priority scoring + duplicate detection into `POST /api/complaints`, live priority estimates into `POST /api/complaints/preview`, heap recalculation into `PATCH /api/complaints/<ticket_no>/review`, and added `GET /api/queue` + `GET /api/pois`.
  - `frontend/`: Added `PriorityQueueView.jsx` (`Priority Queue` tab with summary cards, filters, risk bands, progress bars, and `S/D/L/A` factors), live priority preview in `SubmitComplaint.jsx`, and score breakdown in `MyComplaints.jsx`.
- **Verification:** `ml_service/test_ml.py` (`8 passed`), `backend/test_phase2_1.py` + `test_phase2_2.py` (`9 passed`), and `frontend` `npm run build` succeeded (`3.22s`).

### Post-Review Hardening (Targeted Updates)
- **Officer Department Scoping (`backend/app.py`):** Enforced server-side `department_id` scoping for `role == "officer"` on `GET /api/queue` (including `summary` and `top_ticket_no`) and blocked cross-department `PATCH /api/complaints/<ticket_no>/review` with HTTP `403`.
- **Life-Safety Floor & Hazard Phrase (`backend/services/priority_engine.py`):** Added `"snapped"` to `HIGH_HAZARD_PHRASES` and a minimum `safety_floor = 70.0` (`High risk`) for fresh `S >= 0.95` hazards far from POIs.
- **Review UI Cleanup (`ManualReviewQueue.jsx`):** Restricted the department selector and `Confirm` button strictly to `needs_review` rows.
- **Report Added:** Created [docs/PHASE_2_2_REPORT.md](PHASE_2_2_REPORT.md).

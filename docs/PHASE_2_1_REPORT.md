# Phase 2.1 Technical & Evaluation Report (Modules 1 & 2)

**Scope:** Complaint Intake, Multilingual Preprocessing, Automated Linear SVM Classification, and Low-Confidence Manual Review.

---

## 1. Architecture & Data Flow

```text
Citizen Browser (React + Leaflet + Web Speech / WAV)
   │  REST (JSON / multipart photo / WAV audio)
   ▼
Application Layer (Flask API — port 5000, SQLAlchemy ORM)
   │  Internal HTTP JSON / multipart
   ▼
Intelligence Layer (Isolated Flask ML Service — port 5001)
   ├─ Language Detection + Translation (Malayalam → English)
   ├─ NLTK Preprocessing (Markup strip → Tokenize → Stopwords → Lemmatize)
   ├─ TF-IDF Vectorizer (1–2 ngrams, sublinear TF)
   └─ Cost-Sensitive Linear SVM (class_weight="balanced") + Margin Check
```

---

## 2. REST API Endpoints Implemented in Phase 2.1

| Method & Path | Purpose | Auth |
| --- | --- | --- |
| `GET /api/health` | Service status & complaint count | Public |
| `GET /api/departments` | List the 5 municipal departments | Public |
| `GET /api/ml-metrics` | Proxy Linear SVM evaluation metrics from ML service | Public |
| `POST /api/auth/login` | Email + password JWT sign-in | Public |
| `POST /api/auth/register` | Register verified citizen account | Public |
| `POST /api/auth/send-otp` / `verify-otp` | Email OTP verification flow | Public |
| `PATCH /api/auth/profile` | Update name & preferred intake language | Authenticated |
| `POST /api/complaints/preview` | Live AI department routing & lemma preview | Public |
| `POST /api/transcribe` | Speech-to-text WAV transcription (`auto`, `ml-IN`, `en-IN`) | Public |
| `POST /api/complaints` | Validate input (10–500 chars, GPS, ≤3 photos), classify & issue Ticket ID | Public / Citizen |
| `GET /api/complaints` | List complaints (`?needs_review=true` filter) | Public |
| `GET /api/complaints/<ticket_no>` | Intake receipt, translated text, attachments & history log | Public |
| `PATCH /api/complaints/<ticket_no>/review` | Official confirms/reassigns department for low-confidence tickets | Officer / Admin |

---

## 3. Linear SVM Evaluation Metrics (`ml_service/artifacts/metrics.json`)

- **Dataset:** 154 samples across 5 departments (`ELB`, `GMC`, `PWD`, `SWA`, `WSB`), stratified **80:20 split** (`123` train / `31` test) + **5-fold cross-validation**.
- **Held-Out Test Accuracy:** **93.55%** *(Target ≥ 85%)*
- **Macro Precision / Recall / F1:** **0.9444 / 0.9444 / 0.9414** *(Target ≥ 0.80)*
- **5-Fold CV Macro F1:** **0.9304 ± 0.0784**
- **Average Inference Latency:** **0.292 ms / complaint** *(Target < 1,000 ms)*
- **Malayalam Evaluation Set (10 paired complaints):** English reference accuracy **100%** vs. Translated Malayalam accuracy **100%**.

### Confusion Matrix (Test Split, `classes = [ELB, GMC, PWD, SWA, WSB]`)

| True \ Pred | ELB | GMC | PWD | SWA | WSB |
| --- | :-: | :-: | :-: | :-: | :-: |
| **ELB** | 5 | 0 | 0 | 0 | 0 |
| **GMC** | 0 | 5 | 1 | 0 | 0 |
| **PWD** | 1 | 0 | 8 | 0 | 0 |
| **SWA** | 0 | 0 | 0 | 5 | 0 |
| **WSB** | 0 | 0 | 0 | 0 | 6 |

### Confidence Margin Threshold Curve (`CONFIDENCE_THRESHOLD = 0.25`)

| Margin Threshold | Manual Review Share | Auto-Routed Accuracy |
| :-: | :-: | :-: |
| `0.10` | 6.45% | 96.55% |
| `0.15` | 9.68% | 100.0% |
| `0.20` | 12.90% | 100.0% |
| **`0.25` (active)** | **12.90%** *(Target ≤ 15%)* | **100.0%** |
| `0.35` | 19.35% | 100.0% |
| `0.50` | 29.03% | 100.0% |

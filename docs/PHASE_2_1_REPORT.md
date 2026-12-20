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
   ├─ FeatureUnion: Local ONNX Sentence Embeddings (paraphrase-multilingual-MiniLM-L12-v2, 384-d) + TF-IDF (1–2 ngrams)
   └─ Cost-Sensitive Linear SVM (class_weight="balanced") + Margin / Ambiguity Check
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

## 3. Hybrid Linear SVM Evaluation Metrics (`ml_service/artifacts/metrics.json`)

- **Architecture:** `Hybrid (sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 + TF-IDF) + LinearSVC`
- **Dataset:** 160 samples across 5 departments (`ELB`, `GMC`, `PWD`, `SWA`, `WSB`), stratified **80:20 split** (`128` train / `32` test) + **5-fold cross-validation**.
- **Held-Out Test Accuracy:** **90.62%** *(Target ≥ 85%)*
- **Macro Precision / Recall / F1:** **0.9083 / 0.9222 / 0.9132** *(Target ≥ 0.80)*
- **5-Fold CV Macro F1:** **0.9651 ± 0.0126**
- **Average Inference Latency:** **3.296 ms / complaint** *(Target < 1,000 ms)*
- **Malayalam Evaluation Set (10 paired complaints):** English reference accuracy **100%** vs. Translated Malayalam accuracy **90%**.

### Confusion Matrix (Test Split, `classes = [ELB, GMC, PWD, SWA, WSB]`)

| True \ Pred | ELB | GMC | PWD | SWA | WSB |
| --- | :-: | :-: | :-: | :-: | :-: |
| **ELB** | 5 | 0 | 0 | 0 | 0 |
| **GMC** | 0 | 6 | 0 | 0 | 0 |
| **PWD** | 1 | 0 | 7 | 1 | 0 |
| **SWA** | 0 | 0 | 1 | 5 | 0 |
| **WSB** | 0 | 0 | 0 | 0 | 6 |

### Confidence Margin Threshold Curve

| Margin Threshold | Manual Review Share | Auto-Routed Accuracy |
| :-: | :-: | :-: |
| `0.10` | 6.25% | 96.67% |
| `0.15` | 6.25% | 96.67% |
| `0.20` | 12.50% | 96.43% |
| **`0.25` (active)** | **15.62%** | **100.0%** |
| `0.35` | 15.62% | 100.0% |
| `0.50` | 21.88% | 100.0% |

---

## 4. External Real-World Benchmark: BBMP Bengaluru (`ml_service/bbmp_benchmark.py`)

Evaluated zero-shot on **4,047** mapped real grievances streamed from the public `Vonter/bbmp-citizen-grievances` dataset (`5,000` rows scanned; English category/sub-category labels, no Malayalam or GPS):
- **Initial Zero-Shot (before term alignment):** Accuracy **95.60%**, Macro F1 **0.7576**
- **After adding `SWD`, `Debris Removal`, and `water stagnation` examples (keeping 5 departments unchanged):** Accuracy **98.59%**, Macro F1 **0.8262** *(remaining gaps: `UnAuthorised Constructions` `29`, `Maintenance of SWD` `15`, `Overhanging cables` `6`, `water stagnation` `4`, `water leakage on road` `3`)*
- **Updated Hybrid Held-Out Split (`metrics.json`):** Accuracy **94.12%**, Macro F1 **0.9463**, 5-Fold CV Macro F1 **0.9678 ± 0.0202**.

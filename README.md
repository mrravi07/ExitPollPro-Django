# ExitPollPro — Indian General Election Analytics & ML Platform

**Python 3.12+** | **Django 5.2** | **Scikit-Learn** | **Chart.js 4** | **Docker & Render Ready** | **MIT License**

**ExitPollPro** is a full-stack Django election intelligence and machine learning platform built on the **2019 Indian Lok Sabha General Election** dataset (`59.42 Cr` votes across `2,263` candidate records, `539` constituencies, `133` parties, and `36` States/UTs). It combines single-pass SQL/ORM analytics, an executive Dark/Light glassmorphic Chart.js command center, a searchable & CSV-exportable raw data explorer, a **leak-free Scikit-Learn winner classification pipeline**, JSON REST APIs, and production-ready Docker/Render deployment tooling.

---

## Key Features

- **Executive Analytics & ML Dashboard (`/`)**
  - **1-Click Scope Navigation**: Breadcrumb trail (`All India → State → Constituency`), top-state quick-jump pills, and cascading State/UT & Constituency filters.
  - **KPI Strip with Indian Formatting**: Tabular `JetBrains Mono` figures formatted in `en-IN` with compact `Cr` / `L` badges (`59.42 Cr` votes, `BJP` leading at `38.53%` vote share, seats & parties, and live best ML model metrics).
  - **Parliamentary Seat Tally Strip**: Stacked horizontal seat distribution bar colored with authentic Indian party colors and a **272 Majority Mark** indicator on the national view.
  - **Interactive Chart Switchers**: Bar chart toggles seamlessly between **Votes**, **Seats Won**, and **Vote %**; Doughnut chart toggles between **Vote Share** and **Seat Share** with a live center KPI overlay.
  - **Leaderboard & Interactive Drilldowns**: Party performance table with inline vote-share bars and **Strike Rate %**, clickable **Top States by Voter Turnout**, **Highest-Vote Winners**, and full **Candidate Race Breakdown** (with victory margin & vote gap) when viewing any constituency.
  - **Live ML Intelligence Panel**: Interactive multi-metric Chart.js model comparison (Accuracy, F1, ROC-AUC), normalized pre-election feature importance bars, and a native color-coded **2×2 Confusion Matrix** grid.
  - **Dark / Light Theme Switcher**: Persisted in `localStorage` with live Chart.js theme synchronization.
- **Leak-Free ML Winner Prediction Pipeline** — Compares **Logistic Regression**, **Random Forest**, and **Gradient Boosting** using 5-fold Stratified Cross-Validation strictly on pre-election candidate & constituency features (excluding post-poll vote totals to prevent target leakage). Persists live accuracy, precision, recall, F1, ROC-AUC, feature importances, and confusion matrix data/charts to `MLResult`.
- **Searchable Raw Data Explorer (`/datasets/results/2019/raw/`)** — Full-text search across candidates, constituencies, parties, and states; multi-filter toolbar (state, party, winners-only, sort order); server-side pagination; and one-click **Export Filtered CSV**.
- **Validated User Feedback System (`/feedback/`)** — Django `ModelForm` validation, CSRF protection, Post/Redirect/Get (PRG) flow, Django flash messages, and recent community submissions.
- **Technical & ML Evaluation Report (`/report/`)** — Live dataset coverage stats, side-by-side ML benchmarks, confusion matrix gallery, and built-in API documentation.
- **JSON REST API & Health Probe** — Clean read-only JSON endpoints (`/api/v1/summary/`, `/api/v1/constituencies/`, `/api/v1/ml-metrics/`) plus a container-ready `/health/` database readiness probe.
- **Production Architecture** — Environment-driven settings, WhiteNoise static compression, PostgreSQL support via `DATABASE_URL`, structured logging, security headers, `Dockerfile`, `render.yaml`, and GitHub Actions CI.

---

## Visual Highlights

### Executive Election Analytics & ML Dashboard (Live UI)
![ExitPollPro Analytics Dashboard](docs/images/dashboard_preview.png)

### 2019 Lok Sabha Election Overview (Live SQL/ORM Aggregation)
![2019 Lok Sabha Election Overview](docs/images/election_overview_charts.png)

### Leak-Free ML Model Benchmarks & Predictive Signals
![ML Model Benchmarks and Feature Importances](docs/images/ml_benchmarks.png)

---

## System Architecture

```mermaid
flowchart LR
    CSV["2019 Lok Sabha CSV (2,263 rows)"] --> Loader["manage.py loadelection2019 (Atomic Bulk Insert)"]
    CSV --> ML["manage.py train_ml_models (5-Fold Stratified CV)"]
    Loader --> DB[("SQLite / PostgreSQL (Indexed Models)")]
    ML --> DB
    ML --> Artifacts["Confusion Matrix PNGs & Joblib Pipeline"]
    DB --> Analytics["exitpoll/services/analytics.py (Single-Pass ORM)"]
    Analytics --> Views["Django Web Views (Dashboard, Explorer, Report, Feedback)"]
    Analytics --> API["JSON REST API (/api/v1/* & /health/)"]
```

---

## Verified ML Model Benchmarks

Models predict binary candidate victory (`WINNER ∈ {0, 1}`) on `2,018` candidate rows (`245` NOTA rows excluded; `1,614` train / `404` stratified holdout test) using **strictly pre-election features**:
*Party Group, State, Gender, Category, Education, Age, Criminal Cases, Criminal Record Flag, Log Assets, Log Liabilities, Asset-to-Liability Ratio, Total Electors, and Contestants per Seat.*

| Model | Accuracy | Precision | Recall | F1 Score | ROC-AUC | 5-Fold CV F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Logistic Regression** *(Best by F1)* | **85.40%** | 69.92% | **79.63%** | **74.46%** | 89.21% | **71.48% ± 2.63%** |
| **Random Forest** | **85.64%** | 73.58% | 72.22% | 72.90% | 90.53% | 70.88% ± 2.25% |
| **Gradient Boosting** | 85.15% | **76.67%** | 63.89% | 69.70% | **91.38%** | 71.36% ± 3.12% |

> All metrics above are dynamically generated by `python manage.py train_ml_models` and persisted in the `MLResult` table — never hardcoded in views or templates.

### Confusion Matrix Gallery

| Logistic Regression *(Best by F1)* | Random Forest | Gradient Boosting |
| :---: | :---: | :---: |
| ![Logistic Regression Confusion Matrix](docs/images/logistic_regression_cm.png) | ![Random Forest Confusion Matrix](docs/images/random_forest_cm.png) | ![Gradient Boosting Confusion Matrix](docs/images/gradient_boosting_cm.png) |

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.12+, Django 5.2, Gunicorn, WhiteNoise |
| **Database** | SQLite (local dev), PostgreSQL via `dj-database-url` (production) |
| **Machine Learning** | Scikit-Learn (`Pipeline`, `ColumnTransformer`, `StratifiedKFold`), Pandas, NumPy, Matplotlib, Joblib |
| **Frontend** | Responsive HTML5/CSS3 (Glassmorphic Dark/Light UI, `Plus Jakarta Sans` + `JetBrains Mono`), Chart.js 4, Font Awesome 6 |
| **DevOps & Quality** | Docker, Render Blueprint (`render.yaml`), GitHub Actions CI, Django Test Suite |

---

## Local Setup & Quickstart

### 1. Clone & Create Virtual Environment
```bash
git clone https://github.com/RaviRjput/ExitPollPro-Django.git
cd ExitPollPro-Django

python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Apply Migrations, Ingest Dataset & Train ML Models
```bash
cd ExitPollPro
python manage.py migrate
python manage.py loadelection2019
python manage.py train_ml_models
```

### 3. Start the Development Server
```bash
python manage.py runserver
```
Open `localhost:8000` in your browser.

---

## REST API Endpoints

| Endpoint | Method | Query Parameters | Purpose |
| :--- | :---: | :--- | :--- |
| `/health/` | `GET` | — | Database connectivity & record count probe |
| `/api/v1/summary/` | `GET` | `state`, `constituency` | KPIs, victory margin, party leaderboard, best ML model |
| `/api/v1/constituencies/` | `GET` | `q`, `state`, `party`, `winners`, `sort`, `page`, `page_size` | Paginated constituency results JSON |
| `/api/v1/ml-metrics/` | `GET` | — | All trained ML model benchmarks, confusion matrices & feature importances |

---

## Environment Variables

Configure via a `.env` file in the project root (never commit `.env` to version control) or your cloud provider's environment settings:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DJANGO_SECRET_KEY` | Dev fallback | Cryptographically strong secret key (**required** in production) |
| `DJANGO_DEBUG` | `True` | Set to `False` in production |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost,.onrender.com` | Comma-separated allowed hostnames |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Local & Render defaults | Comma-separated trusted origins |
| `DATABASE_URL` | *(unset → SQLite)* | PostgreSQL connection string for production |
| `DJANGO_TIME_ZONE` | `Asia/Kolkata` | Application timezone |
| `DJANGO_LOG_LEVEL` | `INFO` | Logging verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |

---

## Deployment

### Docker
```bash
docker build -t exitpollpro:latest .
docker run -p 8000:8000 \
  -e DJANGO_SECRET_KEY="your-production-secret-key" \
  -e DJANGO_ALLOWED_HOSTS="localhost,127.0.0.1" \
  exitpollpro:latest
```

### Render (Blueprint)
This repository includes `render.yaml` and `ExitPollPro/build.sh` for one-click deployment on Render with a managed PostgreSQL database, automated `collectstatic`, migrations, data ingestion, ML training, and `/health/` monitoring.

---

## Running Automated Tests

```bash
cd ExitPollPro
python manage.py check
python manage.py test exitpoll --verbosity=2
```

---

## Project Structure

```text
MyElectionProject/
├── .github/workflows/ci.yml        # GitHub Actions CI pipeline
├── Dockerfile                      # Production container build (Gunicorn + non-root)
├── render.yaml                     # Render Infrastructure-as-Code blueprint
├── requirements.txt                # Clean UTF-8 production dependencies
├── LICENSE                         # MIT License
├── README.md                       # Project documentation
└── ExitPollPro/
    ├── build.sh                    # Production build script
    ├── manage.py
    ├── datasets/
    │   └── india_2019_raw.csv      # 2019 Lok Sabha Election dataset
    ├── ExitPollPro/
    │   ├── settings.py             # Environment-driven production settings
    │   └── urls.py
    └── exitpoll/
        ├── admin.py                # Customized Django Admin
        ├── forms.py                # Validated FeedbackForm
        ├── models.py               # Indexed models & MLResult metrics schema
        ├── tests.py                # Unit & integration test suite
        ├── urls.py                 # Web & REST API routes
        ├── views.py                # Refactored views & JSON API endpoints
        ├── services/
        │   ├── analytics.py        # Single-pass ORM analytics & CSV export
        │   └── ml_pipeline.py      # Leak-free Scikit-Learn training pipeline
        ├── management/commands/
        │   ├── loadelection2019.py # Atomic bulk dataset loader
        │   └── train_ml_models.py  # CLI ML training & evaluation command
        └── templates/
            ├── base.html           # Shared glassmorphic Dark/Light layout & theme switcher
            ├── ml_dashboard.html   # Executive election command center & ML dashboard
            ├── raw_data_dashboard.html # Searchable/exportable data explorer
            ├── report.html         # Live ML & architecture report
            └── feedback.html       # Validated feedback submission page
```

---

## Author

**Ravi Kumar Singh**

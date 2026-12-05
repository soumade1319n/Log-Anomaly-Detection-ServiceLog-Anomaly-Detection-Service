# LogGuard — HDFS Log Anomaly Detection Service

An end-to-end ML & DevOps web application that parses HDFS server logs using **Drain3**, builds per-block event-count feature vectors, and scores each block session for anomalies via a **FastAPI** REST API and a **React + Recharts** dashboard.

> **Live Demo:** _Add your deployed Render URL here once connected (e.g. `https://log-anomaly-ui.onrender.com`)._  
> **Cold-Start Note:** Hosted on Render's free tier, the backend API spins down after 15 minutes of inactivity. The first request after idle may take **30–50 seconds** to wake the container; subsequent requests complete in milliseconds.

---

## Architecture

```mermaid
flowchart LR
    U[Browser / React + Recharts UI] -->|POST /predict or /predict/lines| API[FastAPI Service]
    U -->|GET /metrics, /health| API
    subgraph Inference Pipeline
        API --> P[Drain3 Log Parser\nreuses frozen training templates]
        P --> F[Block Feature Builder\ngroups by blk_ID -> event-count vector]
        F --> M[Random Forest Classifier\nmodel.joblib]
    end
    M -->|Per-block scores, summary & top templates| API
    API -->|JSON response, zero log persistence| U
```

---

## Key Features

- **File Upload & Paste Support (`FR1`)**: Upload `.log` or `.txt` files up to **20 MB** or paste raw HDFS log lines directly.
- **One-Click Demo (`FR6`)**: **"Use sample log"** button scores a built-in multi-block HDFS log immediately without needing a file.
- **Frozen Drain3 Template Parsing (`FR2`, `FR3`)**: Reuses the exact Drain3 prefix tree and masking rules (`<BLK>`, `<IP>`, `<PATH>`, `<NUM>`) learned during training—never mutates templates at inference time.
- **Interactive Dashboard (`FR5`, `FR8`)**: Normal vs. Anomalous block counts, Recharts distribution & top-template charts, sortable/searchable block predictions table, and one-click **CSV export**.
- **Model Evaluation Page (`FR9`)**: Displays precision, recall, F1 score, ROC-AUC, confusion matrix, and benchmark comparison across **Logistic Regression**, **Random Forest**, and **Isolation Forest**.
- **Stateless & Secure**: Validates file extension and size (`<= 20 MB`), logs request latency (`X-Process-Time-Ms`), and stores **zero** uploaded log data after returning the response.

---

## Tech Stack

| Layer | Choice |
|---|---|
| Log Parser | Drain3 (`TemplateMiner` in read-only match mode) |
| ML Model | scikit-learn (`RandomForestClassifier` selected over Logistic Regression & Isolation Forest) |
| Backend | FastAPI + Uvicorn + Pydantic v2 |
| Frontend | React 18 + Vite + Recharts |
| Containers | Docker + Docker Compose |
| CI/CD & Registry | GitHub Actions + GitHub Container Registry (`ghcr.io`) |
| Hosting | Render (free tier Docker Web Service + Static Site) |

---

## API Endpoints

| Endpoint | Method | Input | Output |
|---|---|---|---|
| `/health` | `GET` | — | Service status, `model_version`, `selected_model`, `templates_loaded` |
| `/predict` | `POST` | Multipart `.log` or `.txt` file (`<= 20 MB`) | Summary counts, per-block anomaly flags & scores, top Drain3 templates |
| `/predict/lines` | `POST` | JSON `{ "lines": ["..."] }` | Same as `/predict` |
| `/metrics` | `GET` | — | Held-out test precision, recall, F1, confusion matrix, and model comparison |

---

## Quick Start

### Option 1: Docker Compose (Recommended)

```bash
docker compose up --build
```

- **Frontend UI**: http://localhost:3000  
- **Backend API & Docs**: http://localhost:8000/docs  
- **Health Check**: http://localhost:8000/health

### Option 2: Local Development (Python + Node)

1. **Backend**:
   ```bash
   python -m venv .venv
   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
   # macOS/Linux: source .venv/bin/activate
   pip install -r backend/requirements.txt -r ml/requirements.txt
   uvicorn backend.app.main:app --reload --port 8000
   ```

2. **Frontend**:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   Open http://localhost:5173 (Vite proxies `/api/*` to `http://127.0.0.1:8000`).

---

## Retraining on Loghub HDFS

The repository ships with pre-trained artifacts under [`artifacts/`](artifacts) trained with a fixed random seed (`42`) and stratified 80/20 block split.

To retrain on the full official **Loghub HDFS_v1** dataset from Zenodo:

```bash
python -m ml.download_data --out-dir data/HDFS_v1
python -m ml.train --data-dir data/HDFS_v1 --artifacts-dir artifacts --seed 42
```

To regenerate the benchmark artifacts locally without downloading external data:

```bash
python -m ml.train --artifacts-dir artifacts --num-blocks 5000 --seed 42
```

See [`ml/notebooks/hdfs_anomaly_detection.ipynb`](ml/notebooks/hdfs_anomaly_detection.ipynb) for the Week 1 exploratory training workflow.

---

## Testing & Linting

```bash
ruff check backend ml
pytest -v backend/tests
cd frontend && npm run build
```

---

## CI/CD & Render Deployment

On every push to `main`, [`.github/workflows/ci-cd.yml`](.github/workflows/ci-cd.yml):
1. Runs `ruff check`, `pytest`, and `npm run build`.
2. Builds backend and frontend Docker images and pushes them to `ghcr.io`.
3. Runs a container smoke test against `/health`.
4. Triggers Render deploy hooks (when configured) and verifies the live `/health` endpoint.

### Render Setup
1. Connect this GitHub repo to Render using [`render.yaml`](render.yaml) (Blueprint).
2. Add optional GitHub Actions secrets for automated CD smoke checks:
   - `RENDER_DEPLOY_HOOK_BACKEND`
   - `RENDER_DEPLOY_HOOK_FRONTEND`
   - `RENDER_HEALTH_URL` (e.g., `https://log-anomaly-api.onrender.com/health`)


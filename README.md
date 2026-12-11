# TrafficEye AI — Intelligent Traffic Violation Detection System

Production-style AI traffic surveillance platform using **YOLO11**, **ByteTrack / DeepSORT**, **PaddleOCR**, **FastAPI**, **PostgreSQL 16**, and **React 18 + TypeScript**.

## Key Features
- **Real-time Multi-Object Detection & Tracking**: Detects `car`, `motorcycle`, `bus`, `truck`, `bicycle`, `person`, and `traffic_light` via YOLO11 (CUDA FP16, CPU fallback, ONNX/TensorRT ready) tracked across frames with switchable `ByteTrack` or `DeepSORT`.
- **Violation Rule Engine (Plugin Architecture)**:
  - **Active by default**: Red-Light Jumping (`RED_LIGHT`), Wrong-Way Driving (`WRONG_WAY`), Riding Without Helmet (`NO_HELMET`).
  - **Extensible plugins (disabled by default)**: Over-Speeding (`OVER_SPEED`), Triple Riding (`TRIPLE_RIDING`), Stop-Line Crossing (`STOP_LINE`).
- **Indian ANPR / Licence Plate OCR**: Contour/YOLO localization, CLAHE + deskew + 2-line plate splitting, PaddleOCR, Indian Standard (`MH12AB1234`, `DL3CAF0001`) & BH-series (`22BH1234AA`) regex/state validation, and confidence-weighted multi-frame character voting.
- **Tamper-Evident Evidence & Human-in-the-Loop Review**: Captures annotated snapshot, clean original frame, vehicle crop, plate crop, async H.264/MP4 clip, and SHA-256 hashes. No automated penalties — human reviewers confirm or reject before generating draft e-Challan PDFs.
- **Control-Room Dashboard**: Dark-mode-first UI with live WebSocket alerts, 1/4/9 live camera grid, interactive HTML5 Canvas Zone Editor, video upload with live progress, analytics & Leaflet hotspot map, PDF/CSV/XLSX reports, RBAC, and audit logging.

## Architecture Overview
```text
Video Sources (Upload / RTSP / Webcam)
   │
   ▼
AI Worker Process (FrameReader -> YOLO11 -> ByteTrack/DeepSORT -> Rules + OCR -> EvidenceBuilder)
   │
   ▼
FastAPI Backend (REST + WebSockets + EventBus + Worker Supervisor) ── PostgreSQL 16 ── Local/S3 Storage
   │
   ▼
React 18 TypeScript Control Room Dashboard
```
See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/DECISIONS.md](docs/DECISIONS.md) for details.

## Dashboard & UI Modules
- **Dashboard (`/`)**: KPI cards, live violation feed, timeseries, type breakdown, hourly IST heatmap, hotspots.
- **Live Monitor (`/live`)**: 1/4/9 camera grid with flashing violation borders and fullscreen view.
- **Zone Editor (`/cameras/:id/config`)**: Draw stop lines, red-light polygons, directional lanes, and signal ROIs.
- **Violations & Detail (`/violations`, `/violations/:id`)**: Bulk review, lightbox gallery, video clip player, SHA-256 verification, and e-Challan draft PDF.
- **Reports & Admin (`/reports`, `/users`, `/settings`, `/audit-logs`)**: Async PDF/CSV/XLSX exports, RBAC user management, fine schedule, and immutable audit log.

## Quick Start — Docker (Recommended)
1. Copy environment template:
   ```bash
   cp .env.example .env
   ```
2. Start all services (CPU):
   ```bash
   docker compose up --build
   ```
   Or with NVIDIA GPU acceleration:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build
   ```
3. Open:
   - Dashboard: `http://localhost:5173` (default admin from `.env.example`: `admin@trafficeye.ai` / `ChangeMe123!`)
   - API Swagger Docs: `http://localhost:8000/docs`

## Local Development Setup (Without Docker)
1. Create `.env` from `.env.example` (set `DATABASE_URL=sqlite+aiosqlite:///./trafficeye_dev.db` for local SQLite dev, or point to local PostgreSQL 16).
2. Backend & AI Engine setup:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -e ".\ai_engine[vision,dev]" -e ".\backend[dev]"
   cd backend
   alembic upgrade head
   cd ..
   python scripts\create_admin.py
   python scripts\seed_demo.py   # optional demo data for presentations
   ```
3. Download pretrained COCO YOLO11 weights:
   ```powershell
   python -m trafficeye.scripts.download_weights --model yolo11n.pt
   ```
4. Start backend & frontend:
   ```powershell
   cd backend; uvicorn app.main:app --reload
   cd frontend; npm install; npm run dev
   ```

## Standalone AI Engine CLI & Benchmark
Run inference on any video without starting the database or backend:
```bash
python -m trafficeye.scripts.run_on_video \
  --source sample_data/traffic.mp4 \
  --camera-config ai_engine/trafficeye/config/camera_example.yaml \
  --save-output sample_data/out.mp4 \
  --no-db
```
Benchmark stage latencies & FPS:
```bash
python -m trafficeye.scripts.benchmark --frames 60 --device auto
```

## Calibration & Custom Model Training
- Camera zone calibration walkthrough: [docs/CALIBRATION_GUIDE.md](docs/CALIBRATION_GUIDE.md)
- Custom Indian plate & helmet training guide: [docs/MODEL_TRAINING.md](docs/MODEL_TRAINING.md)
- Full REST/WebSocket endpoint reference: [docs/API.md](docs/API.md)

## Troubleshooting
- **RTSP stream fails to connect**: Verify network reachability and RTSP credentials; the reader automatically retries with exponential backoff and updates camera health logs.
- **PaddleOCR unavailable on constrained host**: TrafficEye AI degrades gracefully — violations continue to be captured and plates are marked `UNREADABLE` with `is_manual_review_required=True`.
- **Browser video clip playback**: Install `ffmpeg` on PATH so `EvidenceBuilder` automatically transcodes MP4 clips to browser-native H.264 (`libx264`).

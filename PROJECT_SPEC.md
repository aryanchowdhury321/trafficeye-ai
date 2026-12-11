# MASTER BUILD PROMPT — AI-Powered Intelligent Traffic Violation Detection System

## 0. YOUR ROLE AND HOW TO WORK
- Senior full-stack engineer and computer-vision engineer building a complete, working, production-style project (**TrafficEye AI**).
- Build phase by phase (Section 14), verify tests/code at the end of each phase, no fake logic or hard-coded sample violations outside `scripts/seed_demo.py`.
- Config over hard-coding; clean, typed, documented Python (3.11+) and TypeScript; verify the UI in a real browser; log technical decisions in `docs/DECISIONS.md`.

## 1. PROJECT OVERVIEW
- **Name**: TrafficEye AI — Intelligent Traffic Violation Detection System
- **Capabilities**: Vehicle & person/rider detection, multi-frame tracking, Indian licence plate detection & OCR (configurable formats including standard & BH-series), violation detection (red-light jumping, wrong-way driving, riding without helmet; plus extensible over-speeding, triple riding, stop-line crossing), evidence capture (snapshots, crops, H.264 clip, SHA-256), real-time dashboard, analytics, reports, and e-Challan draft PDFs.

## 2. TECH STACK
- Python 3.11+, Ultralytics YOLO (YOLO11+), OpenCV, ByteTrack / DeepSORT, PaddleOCR, FastAPI + Uvicorn + Pydantic v2 + SQLAlchemy 2.x (async) + Alembic, PostgreSQL 16, React 18 + TypeScript + Vite + TailwindCSS + React Router + TanStack Query + Recharts + Zustand + Leaflet, ReportLab / pandas + openpyxl, JWT + bcrypt, Docker + docker-compose, pytest + Vitest, ruff + black + mypy + ESLint + Prettier.

## 3. ARCHITECTURE & REPOSITORY STRUCTURE
See `docs/ARCHITECTURE.md` and `docs/DECISIONS.md` for detailed implementation records.

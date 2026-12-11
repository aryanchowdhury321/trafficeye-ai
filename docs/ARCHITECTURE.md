# TrafficEye AI — System Architecture

## 1. High-Level Topology

```text
 Video Sources (File Upload / RTSP / Webcam)
            │
            ▼
 ┌────────────────────────── AI WORKER (process per camera) ──────────────────────────┐
 │ FrameReader ──► YOLODetector ──► Tracker (ByteTrack / DeepSORT)                    │
 │      │                                 │                                           │
 │      │              ┌──────────────────┼───────────────────────┐                   │
 │      │              ▼                  ▼                       ▼                   │
 │      │   TrafficLightEstimator   PlateDetector + OCR     HelmetDetector            │
 │      │              │                  │                       │                   │
 │      │              └────────► Violation Rule Engine ◄─────────┘                   │
 │      │                                 │                                           │
 │      └─── RingBuffer (5s) ────► EvidenceBuilder (Snapshots, Crops, H.264, SHA256)  │
 └────────────────────────────────────────┬───────────────────────────────────────────┘
                                          │ (DB Persist + EventBus / Internal HTTP)
                                          ▼
                   FastAPI Backend ── PostgreSQL 16 ── StorageBackend (Local / S3)
                                          │
                                 REST + WebSockets
                                          ▼
                              React 18 TypeScript Dashboard
```

## 2. Design Principles
- **Worker Process Isolation**: Heavy PyTorch/YOLO and PaddleOCR inference executes inside spawned child processes (`backend/app/workers/camera_worker.py`) or dedicated background tasks (`video_worker.py`), preventing API event loop starvation.
- **Pluggable Interfaces**:
  - `BaseDetector` (`YOLODetector` supporting `.pt`, `.onnx`, `.engine`, batching, and FP16).
  - `BaseTracker` (`ByteTrackTracker` default, `DeepSortTracker` switchable via `TRACKER` env var).
  - `BaseViolationRule` + `RuleRegistry` (`RED_LIGHT`, `WRONG_WAY`, `NO_HELMET` enabled; `OVER_SPEED`, `TRIPLE_RIDING`, `STOP_LINE` disabled by default).
  - `EventBus` (`PostgresEventBus` via `LISTEN/NOTIFY` on PostgreSQL 16; `MemoryEventBus` on local SQLite dev).
  - `StorageBackend` (`LocalStorageBackend` with path-traversal protection; `S3StorageBackend` for AWS S3 / MinIO).
- **Tamper-Evident Evidence & Human-in-the-Loop**: Every captured artifact computes a SHA-256 digest stored in the `evidence` table and `metadata.json`. Violations enter `pending_review`; a human operator or admin must confirm before any draft e-Challan PDF is issued.
- **Monitoring & Retention**: Workers emit heartbeats every 5 s; a supervisor watchdog marks cameras `offline` after 3 missed heartbeats (15 s). A daily retention job prunes unconfirmed/rejected violation files older than `RETENTION_DAYS` while preserving confirmed cases.

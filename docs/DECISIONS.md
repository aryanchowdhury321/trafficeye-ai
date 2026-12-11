# Architectural & Technical Decisions Log

All notable architectural and engineering decisions for **TrafficEye AI** are recorded here.

---

## ADR-001: Cross-Dialect SQLAlchemy Types (`GUID` & `JSONBType`) with PostgreSQL 16 Primary
- **Date**: 2026-12-06
- **Context**: PostgreSQL 16 is the mandatory production/Docker database, using native `UUID` and `JSONB` columns. On development machines without Docker or local PostgreSQL installed, developers and CI unit tests still need a zero-friction way to run migrations, tests, and local verification.
- **Decision**: Implement `GUID` and `JSONBType` (`TypeDecorator`) in `backend/app/db/types.py` that compile to native `postgresql.UUID` and `postgresql.JSONB` on PostgreSQL, and `CHAR(36)` / `JSON` on SQLite (`sqlite+aiosqlite`).
- **Consequences**: Production and Docker run natively on PostgreSQL 16 with full GIN/JSONB performance, while local Windows development and fast unit tests can run immediately on `aiosqlite` without altering models or queries.

## ADR-002: Direct `bcrypt` Usage Instead of `passlib`
- **Date**: 2026-12-06
- **Context**: `passlib 1.7.4` has known compatibility issues with `bcrypt >= 4.1` and Python 3.12 (`__about__` attribute removal and 72-byte check regressions).
- **Decision**: Use the `bcrypt` package directly in `backend/app/core/security.py` with explicit UTF-8 encoding and 12 rounds.
- **Consequences**: Eliminates deprecation warnings and runtime crashes on Python 3.11/3.12 while maintaining standard bcrypt password hashes.

## ADR-003: Dual `EventBus` Backend (PostgreSQL `LISTEN/NOTIFY` + In-Memory / Internal HTTP)
- **Date**: 2026-12-06
- **Context**: AI worker processes run outside the FastAPI event loop and must broadcast violation events, stats updates, camera statuses, and video processing progress to WebSocket clients.
- **Decision**: Abstract publishing/subscribing behind `EventBus` (`backend/app/events/bus.py`). On PostgreSQL, `PostgresEventBus` uses `LISTEN/NOTIFY` paired with an authenticated `/api/v1/internal/events` HTTP endpoint for cross-process delivery. When running locally on SQLite, `MemoryEventBus` + the internal HTTP endpoint fans out events to WebSocket subscribers.
- **Consequences**: Cleanly extensible to Redis Pub/Sub later with zero changes to workers or WebSocket handlers.

## ADR-004: Python Version Support (`>=3.11,<3.13`)
- **Date**: 2026-12-06
- **Context**: The specification targets Python 3.11 (used in `Dockerfile`), while the local Windows host runs Python 3.12.4.
- **Decision**: Base container images use `python:3.11-slim`, and `pyproject.toml` specifies `requires-python = ">=3.11,<3.13"` so both Docker and local environments work identically.

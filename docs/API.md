# TrafficEye AI — REST & WebSocket API Reference

Base URL: `/api/v1` · Interactive OpenAPI Swagger UI: `/docs`

## Authentication & RBAC
All endpoints except `POST /auth/login`, `POST /auth/refresh`, and `GET /health` require `Authorization: Bearer <access_token>`.
- **admin**: Full access including Users, Settings, Audit Log.
- **operator**: Live monitoring, camera start/stop/calibration, video upload, violation review, report generation.
- **viewer**: Read-only access to dashboards, violations, vehicles, analytics, and report downloads.

## Endpoints Summary

### Auth
- `POST /api/v1/auth/login` — Rate-limited login returning `{ access_token, refresh_token, expires_in, user }`
- `POST /api/v1/auth/refresh` — Rotate access & refresh tokens
- `POST /api/v1/auth/logout` — Record audit logout event
- `GET /api/v1/auth/me` — Current authenticated user profile

### Users (Admin Only)
- `GET /api/v1/users` · `POST /api/v1/users` · `GET /api/v1/users/{id}` · `PATCH /api/v1/users/{id}` · `DELETE /api/v1/users/{id}`

### Cameras & Calibration
- `GET /api/v1/cameras` · `POST /api/v1/cameras` · `GET /api/v1/cameras/{id}` · `PATCH /api/v1/cameras/{id}` · `DELETE /api/v1/cameras/{id}`
- `POST /api/v1/cameras/{id}/start` · `POST /api/v1/cameras/{id}/stop`
- `GET /api/v1/cameras/{id}/snapshot` — Current frame JPEG for Zone Editor
- `GET /api/v1/cameras/{id}/stream` — Annotated MJPEG live stream
- `PUT /api/v1/cameras/{id}/calibration` — Save stop line, red-light zone, lanes, signal ROI, count line
- `PUT /api/v1/cameras/{id}/rules` — Toggle rules & threshold sliders
- `POST /api/v1/cameras/{id}/signal-state` — External traffic signal controller webhook (`RED | YELLOW | GREEN | UNKNOWN`)
- `GET /api/v1/cameras/{id}/health` — FPS, latency, dropped frames history

### Video Uploads
- `POST /api/v1/videos/upload` — Streamed multipart upload (`.mp4`, `.avi`, `.mkv`, `.mov`)
- `GET /api/v1/videos` · `GET /api/v1/videos/{id}` · `POST /api/v1/videos/{id}/process` · `GET /api/v1/videos/{id}/annotated` · `DELETE /api/v1/videos/{id}`

### Violations & Evidence
- `GET /api/v1/violations` — Filterable by `camera_id`, `violation_code`, `status`, `plate`, `vehicle_type`, `min_confidence`, `manual_review_only`, `date_from`, `date_to`
- `GET /api/v1/violations/{id}` — Full violation metadata + evidence URLs + SHA-256 hashes
- `PATCH /api/v1/violations/{id}/review` — Confirm / reject violation, edit plate text, save notes
- `POST /api/v1/violations/bulk-review` — Bulk confirm/reject
- `GET /api/v1/violations/{id}/evidence/{evidence_id}` — Audited evidence file download
- `GET /api/v1/violations/{id}/evidence/{evidence_id}/verify` — Recompute & verify SHA-256 hash
- `GET /api/v1/violations/{id}/challan` — Single-violation system-generated draft e-Challan PDF

### Vehicles, Analytics, Reports & Admin
- `GET /api/v1/vehicles` · `GET /api/v1/vehicles/{id}`
- `GET /api/v1/analytics/summary` · `violations-timeseries` · `traffic-volume` · `heatmap` · `top-offenders` · `hotspots` · `vehicle-distribution`
- `POST /api/v1/reports/generate` · `GET /api/v1/reports` · `GET /api/v1/reports/{id}/download`
- `GET /api/v1/settings` · `PUT /api/v1/settings` (admin)
- `GET /api/v1/audit-logs` (admin)
- `GET /api/v1/health`

### WebSockets
- `WS /api/v1/ws/events?token=<jwt>` — Pushes `violation.created`, `violation.updated`, `camera.status`, `stats.update`, `video.progress`, `signal.update`
- `WS /api/v1/ws/cameras/{id}/frames?token=<jwt>` — Pushes base64-encoded annotated JPEG frames

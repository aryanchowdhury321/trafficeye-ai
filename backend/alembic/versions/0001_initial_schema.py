"""Initial TrafficEye AI database schema.

Revision ID: 0001_initial
Revises: None
Create Date: 2026-12-06 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.db.types import GUID, JSONBType

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "role",
            sa.Enum("admin", "operator", "viewer", name="user_role"),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "cameras",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("location_name", sa.String(length=255), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column(
            "source_type",
            sa.Enum("file", "rtsp", "webcam", name="camera_source_type"),
            nullable=False,
        ),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("resolution", sa.String(length=32), nullable=False),
        sa.Column("fps", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("online", "offline", "error", "stopped", name="camera_status"),
            nullable=False,
        ),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "signal_mode",
            sa.Enum("auto_detect", "manual_roi", "external", "timer", name="signal_mode"),
            nullable=False,
        ),
        sa.Column("signal_timer_config", JSONBType(), nullable=False),
        sa.Column("calibration", JSONBType(), nullable=False),
        sa.Column("enabled_rules", JSONBType(), nullable=False),
        sa.Column("rule_thresholds", JSONBType(), nullable=False),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_cameras_name", "cameras", ["name"])
    op.create_index("ix_cameras_status", "cameras", ["status"])

    op.create_table(
        "vehicles",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("plate_number", sa.String(length=32), nullable=True),
        sa.Column("plate_confidence", sa.Float(), nullable=True),
        sa.Column("vehicle_type", sa.String(length=48), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("total_violations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_vehicles_plate_number", "vehicles", ["plate_number"], unique=True)
    op.create_index("ix_vehicles_vehicle_type", "vehicles", ["vehicle_type"])

    op.create_table(
        "violation_types",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("code", sa.String(length=48), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("default_fine", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_violation_types_code", "violation_types", ["code"], unique=True)

    op.create_table(
        "system_settings",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("key", sa.String(length=96), nullable=False),
        sa.Column("value", JSONBType(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_system_settings_key", "system_settings", ["key"], unique=True)

    op.create_table(
        "video_uploads",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("camera_id", GUID(), sa.ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("annotated_storage_path", sa.Text(), nullable=True),
        sa.Column("duration_s", sa.Float(), nullable=True),
        sa.Column("fps", sa.Float(), nullable=True),
        sa.Column(
            "status",
            sa.Enum("queued", "processing", "completed", "failed", name="video_upload_status"),
            nullable=False,
        ),
        sa.Column("progress_pct", sa.Float(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("uploaded_by", GUID(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_video_uploads_camera_id", "video_uploads", ["camera_id"])
    op.create_index("ix_video_uploads_status", "video_uploads", ["status"])

    op.create_table(
        "violations",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("violation_code", sa.String(length=48), nullable=False),
        sa.Column("camera_id", GUID(), sa.ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "video_upload_id",
            GUID(),
            sa.ForeignKey("video_uploads.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("vehicle_id", GUID(), sa.ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("plate_number", sa.String(length=32), nullable=True),
        sa.Column("plate_confidence", sa.Float(), nullable=True),
        sa.Column("vehicle_type", sa.String(length=48), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("signal_state_at_event", sa.String(length=24), nullable=True),
        sa.Column("details", JSONBType(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending_review",
                "confirmed",
                "rejected",
                "challan_issued",
                name="violation_status",
            ),
            nullable=False,
        ),
        sa.Column("reviewed_by", GUID(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("fine_amount", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("is_manual_review_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_violations_violation_code", "violations", ["violation_code"])
    op.create_index("ix_violations_camera_id", "violations", ["camera_id"])
    op.create_index("ix_violations_video_upload_id", "violations", ["video_upload_id"])
    op.create_index("ix_violations_vehicle_id", "violations", ["vehicle_id"])
    op.create_index("ix_violations_plate_number", "violations", ["plate_number"])
    op.create_index("ix_violations_vehicle_type", "violations", ["vehicle_type"])
    op.create_index("ix_violations_detected_at", "violations", ["detected_at"])
    op.create_index("ix_violations_status", "violations", ["status"])
    op.create_index("ix_violations_is_manual_review_required", "violations", ["is_manual_review_required"])

    op.create_table(
        "evidence",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("violation_id", GUID(), sa.ForeignKey("violations.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "annotated_snapshot",
                "original_frame",
                "vehicle_crop",
                "plate_crop",
                "video_clip",
                name="evidence_type",
            ),
            nullable=False,
        ),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("mime_type", sa.String(length=96), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_evidence_violation_id", "evidence", ["violation_id"])

    op.create_table(
        "traffic_stats",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("camera_id", GUID(), sa.ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bucket_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("vehicle_counts", JSONBType(), nullable=False),
        sa.Column("direction_counts", JSONBType(), nullable=False),
        sa.Column("avg_speed", sa.Float(), nullable=True),
        sa.Column("congestion_level", sa.String(length=24), nullable=False),
    )
    op.create_index("ix_traffic_stats_camera_bucket", "traffic_stats", ["camera_id", "bucket_start"])

    op.create_table(
        "camera_health_logs",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("camera_id", GUID(), sa.ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fps", sa.Float(), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=False),
        sa.Column("dropped_frames", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
    )
    op.create_index("ix_camera_health_logs_camera_id", "camera_health_logs", ["camera_id"])
    op.create_index("ix_camera_health_logs_timestamp", "camera_health_logs", ["timestamp"])

    op.create_table(
        "audit_logs",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("user_id", GUID(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(length=96), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=64), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("metadata", JSONBType(), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_entity_type", "audit_logs", ["entity_type"])
    op.create_index("ix_audit_logs_timestamp", "audit_logs", ["timestamp"])

    op.create_table(
        "reports",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("report_type", sa.String(length=32), nullable=False),
        sa.Column("format", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("parameters", JSONBType(), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=True),
        sa.Column("file_size", sa.BigInteger(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("generated_by", GUID(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_reports_status", "reports", ["status"])


def downgrade() -> None:
    op.drop_table("reports")
    op.drop_table("audit_logs")
    op.drop_table("camera_health_logs")
    op.drop_table("traffic_stats")
    op.drop_table("evidence")
    op.drop_table("violations")
    op.drop_table("video_uploads")
    op.drop_table("system_settings")
    op.drop_table("violation_types")
    op.drop_table("vehicles")
    op.drop_table("cameras")
    op.drop_table("users")

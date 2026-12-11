export type CameraSourceType = 'file' | 'rtsp' | 'webcam';
export type CameraStatus = 'online' | 'offline' | 'error' | 'stopped';
export type SignalMode = 'auto_detect' | 'manual_roi' | 'external' | 'timer';
export type ViolationStatus = 'pending_review' | 'confirmed' | 'rejected' | 'challan_issued';
export type VideoUploadStatus = 'queued' | 'processing' | 'completed' | 'failed';

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface LaneConfig {
  name: string;
  polygon: [number, number][];
  allowed_direction: [number, number];
}

export interface CameraCalibration {
  stop_line: [number, number][];
  red_light_zone: [number, number][];
  traffic_light_roi: number[] | null;
  count_line: [number, number][];
  no_helmet_zone: [number, number][];
  lanes: LaneConfig[];
  speed_calibration?: {
    line_a: [number, number][];
    line_b: [number, number][];
    distance_meters: number;
  } | null;
}

export interface Camera {
  id: string;
  name: string;
  location_name: string;
  latitude: number | null;
  longitude: number | null;
  source_type: CameraSourceType;
  source_url_masked: string;
  resolution: string;
  fps: number;
  status: CameraStatus;
  is_enabled: boolean;
  signal_mode: SignalMode;
  signal_timer_config: Record<string, number>;
  calibration: CameraCalibration;
  enabled_rules: Record<string, boolean>;
  rule_thresholds: Record<string, number>;
  last_heartbeat_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CameraHealthPoint {
  id: string;
  camera_id: string;
  timestamp: string;
  fps: number;
  latency_ms: number;
  dropped_frames: number;
  status: string;
  message: string | null;
}

export interface EvidenceItem {
  id: string;
  violation_id: string;
  type: 'annotated_snapshot' | 'original_frame' | 'vehicle_crop' | 'plate_crop' | 'video_clip';
  storage_path: string;
  mime_type: string;
  file_size: number;
  sha256: string;
  url: string;
  created_at: string;
}

export interface Violation {
  id: string;
  violation_code: string;
  camera_id: string;
  camera_name: string | null;
  video_upload_id: string | null;
  vehicle_id: string | null;
  track_id: number;
  plate_number: string | null;
  plate_confidence: number | null;
  vehicle_type: string;
  detected_at: string;
  confidence: number;
  signal_state_at_event: string | null;
  details: Record<string, unknown>;
  status: ViolationStatus;
  reviewed_by: string | null;
  reviewed_at: string | null;
  review_notes: string | null;
  fine_amount: number;
  is_manual_review_required: boolean;
  thumbnail_url: string | null;
  created_at: string;
}

export interface ViolationDetail extends Violation {
  camera_location: string | null;
  camera_latitude: number | null;
  camera_longitude: number | null;
  evidence: EvidenceItem[];
}

export interface Vehicle {
  id: string;
  plate_number: string | null;
  plate_confidence: number | null;
  vehicle_type: string;
  first_seen_at: string;
  last_seen_at: string;
  total_violations: number;
  is_repeat_offender: boolean;
}

export interface VehicleDetail extends Vehicle {
  violations: Violation[];
}

export interface VideoUpload {
  id: string;
  camera_id: string | null;
  original_filename: string;
  storage_path: string;
  annotated_storage_path: string | null;
  duration_s: number | null;
  fps: number | null;
  status: VideoUploadStatus;
  progress_pct: number;
  error_message: string | null;
  uploaded_by: string | null;
  processed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AnalyticsSummary {
  total_today: number;
  total_yesterday: number;
  pct_change_vs_yesterday: number;
  total_week: number;
  total_month: number;
  pending_reviews: number;
  vehicles_counted_today: number;
  active_cameras: number;
  total_cameras: number;
  by_type: Record<string, number>;
  by_camera: Array<{ camera_id: string; camera_name: string; count: number }>;
}

export interface TimeseriesPoint {
  bucket: string;
  total: number;
  by_type: Record<string, number>;
}

export interface TrafficVolumePoint {
  bucket: string;
  total_vehicles: number;
  vehicle_counts: Record<string, number>;
  avg_speed: number | null;
  congestion_level: string;
}

export interface HeatmapCell {
  day_of_week: number;
  hour: number;
  count: number;
}

export interface TopOffender {
  vehicle_id: string;
  plate_number: string;
  vehicle_type: string;
  total_violations: number;
  last_seen_at: string;
}

export interface CameraHotspot {
  camera_id: string;
  camera_name: string;
  location_name: string;
  latitude: number | null;
  longitude: number | null;
  violation_count: number;
}

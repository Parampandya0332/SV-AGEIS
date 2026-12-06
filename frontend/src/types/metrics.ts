export interface DetectedFace {
  name: string;
  recognized: boolean;
  confidence: number;
  bbox: number[];
}

export interface FrameMetrics {
  camera_id: string;
  person_count: number;
  lighting_status: string | null;
  avg_brightness: number | null;
  violence_detected: boolean;
  violence_confidence?: number | null;
  fall_detected: boolean;
  harassment_detected: boolean;
  harassment_confidence: number | null;
  gender_male_est: number | null;
  gender_female_est: number | null;
  detected_names?: string[];
  detected_faces?: DetectedFace[];
  timestamp: string;
}

export interface MetricSnapshot {
  timestamp: string;
  person_count: number;
  lighting_status: string | null;
  avg_brightness: number | null;
  violence_detected: boolean;
  fall_detected: boolean;
  harassment_detected: boolean;
}

export interface MetricsHistory {
  camera_id: string;
  hours: number;
  count: number;
  snapshots: MetricSnapshot[];
}

export interface DashboardStats {
  total_cameras: number;
  active_cameras: number;
  active_alerts: number;
  pending_validation: number;
  alerts_by_category: Record<string, number>;
  alerts_by_severity: Record<string, number>;
}

export interface RiskTrendsData {
  risk_scores: {
    hour: number;
    score: number;
    incident_count: number;
  }[];
  peak_risk_hour: number | null;
  total_analyzed: number;
  risk_level: "low" | "medium" | "high" | "critical";
}

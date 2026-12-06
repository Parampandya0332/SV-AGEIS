import type { Alert, FrameMetrics } from "./";

export type WSMessageType =
  | "metrics_update"
  | "new_alert"
  | "critical_alarm"
  | "alert_validated"
  | "alert_dismissed"
  | "camera_frame";

export interface WSMessage {
  type: WSMessageType;
  [key: string]: unknown;
}

export interface WSMetricsUpdate extends WSMessage {
  type: "metrics_update";
  camera_id: string;
  person_count: number;
  lighting_status: string | null;
  avg_brightness: number | null;
  gender_male_est: number | null;
  gender_female_est: number | null;
  timestamp: string;
}

export interface WSNewAlert extends WSMessage {
  type: "new_alert";
  alert: Alert;
}

export interface WSCriticalAlarm extends WSMessage {
  type: "critical_alarm";
  alert_id: string;
}

export interface WSAlertValidated extends WSMessage {
  type: "alert_validated";
  alert_id: string;
  service: string;
}

export interface WSAlertDismissed extends WSMessage {
  type: "alert_dismissed";
  alert_id: string;
}

export interface WSCameraFrame extends WSMessage {
  type: "camera_frame";
  camera_id: string;
}

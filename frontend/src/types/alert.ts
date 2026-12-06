export type AlertSeverity = "red" | "orange" | "yellow";
export type AlertStatus = "pending_validation" | "validated" | "dismissed";

export interface Alert {
  id: string;
  camera_id: string;
  timestamp: string;
  category: string;
  severity: AlertSeverity;
  description: string;
  recommended_action: string | null;
  status: AlertStatus;
  operator_id: string | null;
  dispatched_service: string | null;
  validated_at: string | null;
  elevated_metrics: Record<string, unknown> | null;
  gemma_confidence: number | null;
  gemma_rationale: string | null;
  frame_base64: string | null;
}

export interface AlertValidateRequest {
  operator_id: string;
}

export interface AlertDismissRequest {
  operator_id: string;
}

export interface AlertActionRequest {
  operator_id: string;
  action: string;
  notes?: string;
}

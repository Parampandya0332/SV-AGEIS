import { API_URL } from "./utils";
import type { Camera, CameraCreate } from "@/types/camera";
import type { Alert, AlertValidateRequest, AlertDismissRequest } from "@/types/alert";
import type { ThresholdConfig, ThresholdConfigUpdate } from "@/types/threshold";
import type { DashboardStats, MetricsHistory, RiskTrendsData } from "@/types/metrics";
import type { AvailableVideo, KnownFacesResponse } from "@/types/face";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const isFormData = typeof FormData !== "undefined" && options?.body instanceof FormData;
  const headers: HeadersInit = isFormData
    ? { ...options?.headers }
    : { "Content-Type": "application/json", ...options?.headers };

  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers,
  });
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(error.detail || res.statusText);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

// Cameras
export const camerasApi = {
  list: () => request<Camera[]>("/api/cameras"),
  get: (id: string) => request<Camera>(`/api/cameras/${id}`),
  create: (data: CameraCreate) => request<Camera>("/api/cameras", { method: "POST", body: JSON.stringify(data) }),
  uploadVideo: (formData: FormData) =>
    request<Camera>("/api/cameras/upload-video", { method: "POST", body: formData }),
  availableVideos: () => request<AvailableVideo[]>("/api/cameras/available-videos"),
  start: (id: string) => request<Camera>(`/api/cameras/${id}/start`, { method: "POST" }),
  stop: (id: string) => request<Camera>(`/api/cameras/${id}/stop`, { method: "POST" }),
  delete: (id: string) => request<void>(`/api/cameras/${id}`, { method: "DELETE" }),
};

// Known Faces
export const facesApi = {
  list: () => request<KnownFacesResponse>("/api/faces/"),
  reload: () => request<KnownFacesResponse>("/api/faces/reload", { method: "POST" }),
  upload: (formData: FormData) =>
    request<{ message: string; file: string; summary: KnownFacesResponse }>("/api/faces/upload", {
      method: "POST",
      body: formData,
    }),
  delete: (personName: string) =>
    request<{ deleted: string; summary: KnownFacesResponse }>(
      `/api/faces/${encodeURIComponent(personName)}`,
      { method: "DELETE" }
    ),
  updateThreshold: (match_threshold: number) =>
    request<{ match_threshold: number }>("/api/faces/threshold", {
      method: "PUT",
      body: JSON.stringify({ match_threshold }),
    }),
};

// Alerts
export const alertsApi = {
  list: (params?: { severity?: string; status?: string; camera_id?: string; limit?: number }) => {
    const search = new URLSearchParams();
    if (params?.severity) search.set("severity", params.severity);
    if (params?.status) search.set("status", params.status);
    if (params?.camera_id) search.set("camera_id", params.camera_id);
    if (params?.limit) search.set("limit", String(params.limit));
    const qs = search.toString();
    return request<Alert[]>(`/api/alerts${qs ? `?${qs}` : ""}`);
  },
  get: (id: string) => request<Alert>(`/api/alerts/${id}`),
  validate: (id: string, data: AlertValidateRequest) =>
    request<Alert>(`/api/alerts/${id}/validate`, { method: "POST", body: JSON.stringify(data) }),
  dismiss: (id: string, data: AlertDismissRequest) =>
    request<Alert>(`/api/alerts/${id}/dismiss`, { method: "POST", body: JSON.stringify(data) }),
  analyze: (id: string) =>
    request<Alert>(`/api/alerts/${id}/analyze`, { method: "POST" }),
  action: (id: string, data: any) =>
    request<Alert>(`/api/alerts/${id}/action`, { method: "POST", body: JSON.stringify(data) }),
};

// Thresholds
export const thresholdsApi = {
  list: () => request<ThresholdConfig[]>("/api/thresholds"),
  get: (cameraId: string) => request<ThresholdConfig>(`/api/thresholds/${cameraId}`),
  update: (cameraId: string, data: ThresholdConfigUpdate) =>
    request<ThresholdConfig>(`/api/thresholds/${cameraId}`, { method: "PUT", body: JSON.stringify(data) }),
};

// Stats & Metrics
export const statsApi = {
  get: () => request<DashboardStats>("/api/stats"),
  currentMetrics: (cameraId: string) => request<Record<string, unknown>>(`/api/metrics/${cameraId}/current`),
  metricsHistory: (cameraId: string, hours = 1, limit = 500) =>
    request<MetricsHistory>(`/api/metrics/${cameraId}/history?hours=${hours}&limit=${limit}`),
  getRiskTrends: () => request<RiskTrendsData>("/api/metrics/risk-trends"),
};

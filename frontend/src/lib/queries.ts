import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { camerasApi, alertsApi, thresholdsApi, statsApi, facesApi } from "./api-client";
import type { Camera, CameraCreate } from "@/types/camera";
import type { AlertValidateRequest, AlertDismissRequest, AlertActionRequest } from "@/types/alert";
import type { ThresholdConfigUpdate } from "@/types/threshold";

// Cameras
export function useCameras() {
  return useQuery({ queryKey: ["cameras"], queryFn: camerasApi.list });
}

export function useCamera(id: string) {
  return useQuery({ queryKey: ["camera", id], queryFn: () => camerasApi.get(id) });
}

export function useCreateCamera() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: CameraCreate) => camerasApi.create(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cameras"] });
      qc.invalidateQueries({ queryKey: ["thresholds"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });
}

export function useUploadVideoCamera() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (formData: FormData) => camerasApi.uploadVideo(formData),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cameras"] });
      qc.invalidateQueries({ queryKey: ["thresholds"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
      qc.invalidateQueries({ queryKey: ["available-videos"] });
    },
  });
}

export function useAvailableVideos() {
  return useQuery({
    queryKey: ["available-videos"],
    queryFn: camerasApi.availableVideos,
  });
}

export function useStartCamera() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => camerasApi.start(id),
    onMutate: async (id) => {
      await qc.cancelQueries({ queryKey: ["cameras"] });
      await qc.cancelQueries({ queryKey: ["camera", id] });
      const previousCameras = qc.getQueryData<Camera[]>(["cameras"]);
      const previousCamera = qc.getQueryData<Camera>(["camera", id]);
      
      if (previousCameras) {
        qc.setQueryData(["cameras"], (old: Camera[] | undefined) => 
          old ? old.map((c: Camera) => c.id === id ? { ...c, is_active: true } : c) : []
        );
      }
      if (previousCamera) {
        qc.setQueryData(["camera", id], { ...previousCamera, is_active: true });
      }
      return { previousCameras, previousCamera };
    },
    onError: (_err, id, context: { previousCameras?: Camera[]; previousCamera?: Camera } | undefined) => {
      if (context?.previousCameras) qc.setQueryData(["cameras"], context.previousCameras);
      if (context?.previousCamera) qc.setQueryData(["camera", id], context.previousCamera);
    },
    onSettled: (_data, _err, id) => {
      qc.invalidateQueries({ queryKey: ["cameras"] });
      qc.invalidateQueries({ queryKey: ["camera", id] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });
}

export function useStopCamera() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => camerasApi.stop(id),
    onMutate: async (id) => {
      await qc.cancelQueries({ queryKey: ["cameras"] });
      await qc.cancelQueries({ queryKey: ["camera", id] });
      const previousCameras = qc.getQueryData<Camera[]>(["cameras"]);
      const previousCamera = qc.getQueryData<Camera>(["camera", id]);
      
      if (previousCameras) {
        qc.setQueryData(["cameras"], (old: Camera[] | undefined) =>
          old ? old.map((c: Camera) => c.id === id ? { ...c, is_active: false } : c) : []
        );
      }
      if (previousCamera) {
        qc.setQueryData(["camera", id], { ...previousCamera, is_active: false });
      }
      return { previousCameras, previousCamera };
    },
    onError: (_err, id, context: { previousCameras?: Camera[]; previousCamera?: Camera } | undefined) => {
      if (context?.previousCameras) qc.setQueryData(["cameras"], context.previousCameras);
      if (context?.previousCamera) qc.setQueryData(["camera", id], context.previousCamera);
    },
    onSettled: (_data, _err, id) => {
      qc.invalidateQueries({ queryKey: ["cameras"] });
      qc.invalidateQueries({ queryKey: ["camera", id] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });
}

export function useDeleteCamera() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => camerasApi.delete(id),
    onSuccess: (_data, id) => {
      qc.invalidateQueries({ queryKey: ["cameras"] });
      qc.invalidateQueries({ queryKey: ["camera", id] });
      qc.invalidateQueries({ queryKey: ["thresholds"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
      qc.invalidateQueries({ queryKey: ["alerts"] });
    },
  });
}

// Known Faces
export function useKnownFaces() {
  return useQuery({
    queryKey: ["known-faces"],
    queryFn: facesApi.list,
    refetchInterval: 5000,
  });
}

export function useReloadFaces() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => facesApi.reload(),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["known-faces"] }),
  });
}

export function useUploadFace() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (formData: FormData) => facesApi.upload(formData),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["known-faces"] }),
  });
}

export function useDeleteFace() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (personName: string) => facesApi.delete(personName),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["known-faces"] }),
  });
}

export function useUpdateFaceThreshold() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (matchThreshold: number) => facesApi.updateThreshold(matchThreshold),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["known-faces"] }),
  });
}

// Alerts
export function useAlerts(filters?: { severity?: string; status?: string; camera_id?: string; limit?: number }) {
  return useQuery({ queryKey: ["alerts", filters], queryFn: () => alertsApi.list(filters) });
}

export function useAlert(id: string) {
  return useQuery({ queryKey: ["alert", id], queryFn: () => alertsApi.get(id) });
}

export function useValidateAlert() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: AlertValidateRequest }) => alertsApi.validate(id, data),
    onSuccess: (_data, { id }) => {
      qc.invalidateQueries({ queryKey: ["alerts"] });
      qc.invalidateQueries({ queryKey: ["alert", id] });
    },
  });
}

export function useDismissAlert() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: AlertDismissRequest }) => alertsApi.dismiss(id, data),
    onSuccess: (_data, { id }) => {
      qc.invalidateQueries({ queryKey: ["alerts"] });
      qc.invalidateQueries({ queryKey: ["alert", id] });
    },
  });
}

export function useAnalyzeAlert() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => alertsApi.analyze(id),
    onSuccess: (data, id) => {
      // Update the specific alert in cache immediately with the response
      qc.setQueryData(["alert", id], data);
      // Also invalidate list so it reflects gemma_rationale
      qc.invalidateQueries({ queryKey: ["alerts"] });
    },
  });
}

export function useAlertAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: AlertActionRequest }) => alertsApi.action(id, data),
    onSuccess: (_data, { id }) => {
      qc.invalidateQueries({ queryKey: ["alerts"] });
      qc.invalidateQueries({ queryKey: ["alert", id] });
    },
  });
}

export function useRiskTrends() {
  return useQuery({ queryKey: ["risk-trends"], queryFn: statsApi.getRiskTrends });
}

// Thresholds
export function useThresholds() {
  return useQuery({ queryKey: ["thresholds"], queryFn: thresholdsApi.list });
}

export function useUpdateThreshold() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ cameraId, data }: { cameraId: string; data: ThresholdConfigUpdate }) =>
      thresholdsApi.update(cameraId, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["thresholds"] }),
  });
}

// Stats
export function useStats() {
  return useQuery({ queryKey: ["stats"], queryFn: statsApi.get, refetchInterval: 10000 });
}

// Metrics
export function useMetricsHistory(cameraId: string, hours = 1) {
  return useQuery({
    queryKey: ["metrics", cameraId, "history", hours],
    queryFn: () => statsApi.metricsHistory(cameraId, hours),
    enabled: !!cameraId,
  });
}

export function useCurrentMetrics(cameraId: string) {
  return useQuery({
    queryKey: ["metrics", cameraId, "current"],
    queryFn: () => statsApi.currentMetrics(cameraId),
    enabled: !!cameraId,
    refetchInterval: 5000,
  });
}

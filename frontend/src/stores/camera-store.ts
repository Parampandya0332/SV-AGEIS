import { create } from "zustand";
import type { FrameMetrics } from "@/types/metrics";

type Bounds = [number, number, number, number];

export interface PreviewOverlay {
  aspectRatio: number;
  faces: { name: string; recognized: boolean; confidence?: number | null; bbox: Bounds }[];
  events: { label: string; color: string; class_name?: string; bbox: Bounds }[];
}

interface PreviewFrame {
  url: string;
  overlay?: PreviewOverlay;
}

export interface CameraStore {
  liveMetrics: Record<string, Partial<FrameMetrics>>;
  frames: Record<string, PreviewFrame>;
  streamQuality: Record<string, "low" | "medium" | "high">;
  updateMetrics: (cameraId: string, metrics: Partial<FrameMetrics>) => void;
  setFrame: (cameraId: string, data: Blob, overlay?: PreviewOverlay) => void;
  setStreamQuality: (cameraId: string, quality: "low" | "medium" | "high") => void;
  clearMetrics: (cameraId: string) => void;
  clearFrame: (cameraId: string) => void;
}

export const useCameraStore = create<CameraStore>((set) => ({
  liveMetrics: {},
  frames: {},
  streamQuality: {},

  updateMetrics: (cameraId, metrics) =>
    set((state) => ({
      liveMetrics: { ...state.liveMetrics, [cameraId]: metrics },
    })),

  setFrame: (cameraId, data, overlay) => {
    const url = URL.createObjectURL(data);
    set((state) => {
      const previous = state.frames[cameraId];
      if (previous) URL.revokeObjectURL(previous.url);
      return { frames: { ...state.frames, [cameraId]: { url, overlay } } };
    });
  },

  setStreamQuality: (cameraId, quality) =>
    set((state) => ({
      streamQuality: { ...state.streamQuality, [cameraId]: quality },
    })),

  clearMetrics: (cameraId) =>
    set((state) => {
      const next = { ...state.liveMetrics };
      delete next[cameraId];
      return { liveMetrics: next };
    }),

  clearFrame: (cameraId) =>
    set((state) => {
      const frame = state.frames[cameraId];
      if (!frame) return state;
      URL.revokeObjectURL(frame.url);
      const next = { ...state.frames };
      delete next[cameraId];
      return { frames: next };
    }),
}));

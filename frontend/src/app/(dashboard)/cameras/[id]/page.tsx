"use client";

import {
  useCamera,
  useStartCamera,
  useStopCamera,
  useThresholds,
  useUpdateThreshold,
} from "@/lib/queries";
import { useCameraStore } from "@/stores/camera-store";
import { MetricsChart } from "@/components/cameras/metrics-chart";
import { CameraPreview } from "@/components/cameras/camera-preview";
import { useParams } from "next/navigation";
import { useState } from "react";
import {
  ArrowLeft,
  Play,
  Square,
  Users,
  Sun,
  AlertTriangle,
  Activity,
  UserCheck,
  SlidersHorizontal,
} from "lucide-react";
import Link from "next/link";
import { cn } from "@/lib/utils";

export default function CameraDetailPage() {
  const params = useParams();
  const cameraId = params.id as string;
  const { data: camera, isLoading } = useCamera(cameraId);
  const { data: thresholds } = useThresholds();
  const updateThreshold = useUpdateThreshold();

  const liveMetrics = useCameraStore((s) => s.liveMetrics[cameraId]);
  const hasFrame = useCameraStore((s) => Boolean(s.frames[cameraId]));
  const clearFrame = useCameraStore((s) => s.clearFrame);
  const clearMetrics = useCameraStore((s) => s.clearMetrics);

  const cameraData = camera;
  const canonicalId = cameraData?.id || cameraId;

  const quality = useCameraStore((s) => s.streamQuality[canonicalId] || "medium");
  const setQuality = useCameraStore((s) => s.setStreamQuality);

  const startMutation = useStartCamera();
  const stopMutation = useStopCamera();

  const currentThreshold = thresholds?.find((t) => t.camera_id === canonicalId);
  const [draftViolenceSlider, setDraftViolenceSlider] = useState<number | null>(null);
  const violenceSlider = draftViolenceSlider ?? currentThreshold?.violence_threshold ?? 0.82;

  const detectedNames = liveMetrics?.detected_names ?? [];

  const handleSetQuality = (q: "low" | "medium" | "high") => {
    setQuality(canonicalId, q);
  };

  const handleStop = () => {
    stopMutation.mutate(cameraId, {
      onSuccess: () => {
        clearFrame(cameraId);
        clearMetrics(cameraId);
      },
    });
  };

  const handleStart = () => {
    clearFrame(cameraId);
    clearMetrics(cameraId);
    startMutation.mutate(cameraId);
  };

  const handleThresholdSave = (val: number) => {
    setDraftViolenceSlider(val);
    updateThreshold.mutate(
      {
        cameraId: canonicalId,
        data: { violence_threshold: val },
      },
      {
        onSuccess: () => setDraftViolenceSlider(null),
      }
    );
  };

  if (isLoading) {
    return (
      <div className="animate-pulse space-y-4">
        <div className="h-8 w-48 bg-muted rounded" />
        <div className="h-64 bg-muted rounded" />
      </div>
    );
  }

  if (!cameraData) {
    return (
      <div className="text-muted-foreground p-8 text-center bg-card rounded-xl border border-border">
        Camera not found
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Link href="/cameras" className="text-muted-foreground hover:text-foreground">
            <ArrowLeft size={20} />
          </Link>
          <div>
            <h1 className="text-xl font-semibold tracking-tight">{cameraData.name}</h1>
            <p className="text-xs text-muted-foreground font-mono">{cameraData.id}</p>
          </div>
          <div
            className={cn(
              "ml-2 h-2.5 w-2.5 rounded-full",
              cameraData.is_active ? "bg-emerald-500" : "bg-slate-600"
            )}
          />
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {/* Quick Violence Threshold Control */}
          <div className="flex items-center gap-2 rounded-lg border border-border bg-card px-3 py-1.5">
            <SlidersHorizontal size={13} className="text-red-400" />
            <span className="text-[11px] font-medium text-muted-foreground">Violence Thresh:</span>
            <input
              type="range"
              min="0.30"
              max="0.99"
              step="0.05"
              value={violenceSlider}
              onChange={(e) => setDraftViolenceSlider(parseFloat(e.target.value))}
              onMouseUp={(e) => handleThresholdSave(parseFloat((e.target as HTMLInputElement).value))}
              onTouchEnd={(e) => handleThresholdSave(parseFloat((e.target as HTMLInputElement).value))}
              onKeyUp={(e) => handleThresholdSave(parseFloat((e.target as HTMLInputElement).value))}
              className="w-24 accent-red-500 cursor-pointer"
            />
            <span className="text-xs font-mono font-bold w-9 text-right">
              {violenceSlider.toFixed(2)}
            </span>
          </div>

          {cameraData.is_active && (
            <div className="flex items-center bg-muted rounded-md border border-border p-0.5">
              {(["low", "medium", "high"] as const).map((q) => (
                <button
                  key={q}
                  onClick={() => handleSetQuality(q)}
                  className={cn(
                    "px-2 py-1 text-[10px] uppercase font-bold rounded-sm transition-all",
                    quality === q
                      ? "bg-background text-foreground shadow-sm"
                      : "text-muted-foreground hover:text-foreground hover:bg-background/50"
                  )}
                >
                  {q === "medium" ? "Med" : q}
                </button>
              ))}
            </div>
          )}

          <div className="flex gap-2">
            {cameraData.is_active ? (
              <button
                onClick={handleStop}
                disabled={stopMutation.isPending}
                className="flex items-center gap-1.5 rounded bg-orange-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-orange-700 disabled:opacity-50 transition-colors"
              >
                <Square size={14} />
                Stop
              </button>
            ) : (
              <button
                onClick={handleStart}
                disabled={startMutation.isPending}
                className="flex items-center gap-1.5 rounded bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50 transition-colors"
              >
                <Play size={14} />
                Start
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Live Video Feed */}
      <div className="camera-detail-feed relative overflow-hidden rounded-lg border border-border bg-black">
        {cameraData.is_active && hasFrame ? (
          <>
            <div className="aspect-video">
              <CameraPreview cameraId={cameraId} name={`Live feed from ${cameraData.name}`} />
            </div>
            {/* LIVE indicator */}
            <div className="absolute top-3 left-3 flex items-center gap-1.5 bg-black/60 backdrop-blur-sm rounded-full px-2.5 py-1">
              <span className="h-2 w-2 rounded-full bg-red-500 animate-pulse-dot" />
              <span className="text-[11px] font-semibold text-white tracking-wide">LIVE</span>
            </div>
            {/* Metrics overlay */}
            <div className="absolute bottom-3 left-3 flex flex-wrap items-center gap-3 bg-black/60 backdrop-blur-sm rounded-lg px-3 py-1.5 border border-white/5">
              <span className="text-[11px] font-mono text-white">
                <Users size={12} className="inline mr-1 text-blue-400" />
                {liveMetrics?.person_count ?? 0}
              </span>
              <span className="text-[11px] text-white">
                <Sun size={12} className="inline mr-1 text-yellow-400" />
                {liveMetrics?.lighting_status ?? "—"}
              </span>
              {liveMetrics?.violence_detected && (
                <span className="text-[11px] text-red-500 font-bold animate-pulse-fast flex items-center gap-1">
                  <AlertTriangle size={12} />
                  VIOLENCE
                </span>
              )}
              {liveMetrics?.fall_detected && (
                <span className="text-[11px] text-orange-400 font-bold flex items-center gap-1">
                  <Activity size={12} />
                  FALL
                </span>
              )}
            </div>
          </>
        ) : (
          <div className="aspect-video flex items-center justify-center bg-neutral-900/50">
            <div className="text-center">
              <div className="text-neutral-500 text-sm mb-1">
                {cameraData.is_active ? "Waiting for frames..." : "Camera Offline"}
              </div>
              <div className="text-neutral-500 text-xs font-mono">{cameraData.id}</div>
            </div>
          </div>
        )}
      </div>

      {/* Live metrics cards */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
        <div className="rounded-lg border border-border bg-card p-4 transition-colors hover:border-primary/20">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <UserCheck size={14} className="text-emerald-400" />
            Identified
          </div>
          <div
            className={cn(
              "mt-1 text-sm font-normal truncate",
              detectedNames.length > 0 ? "text-emerald-400" : ""
            )}
            title={detectedNames.join(", ")}
          >
            {detectedNames.length > 0 ? detectedNames.join(", ") : liveMetrics ? "None" : "—"}
          </div>
        </div>

        <div className="rounded-lg border border-border bg-card p-4 transition-colors hover:border-primary/20">
          <div className="flex items-center gap-2 text-sm text-muted-foreground transition-colors group">
            <Users size={14} className="text-blue-400" />
            Person Count
          </div>
          <div className="mt-1 text-2xl font-bold font-mono">
            {liveMetrics?.person_count ?? "—"}
          </div>
        </div>

        <div className="rounded-lg border border-border bg-card p-4 transition-colors hover:border-primary/20">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Sun size={14} className="text-yellow-400" />
            Lighting
          </div>
          <div className="mt-1 text-lg font-bold truncate">
            {liveMetrics?.lighting_status ?? "—"}
          </div>
        </div>

        <div className="rounded-lg border border-border bg-card p-4 transition-colors hover:border-primary/20">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <AlertTriangle size={14} className="text-red-500" />
            Violence
          </div>
          <div
            className={cn(
              "mt-1 text-xl font-bold",
              liveMetrics?.violence_detected ? "text-red-500 animate-pulse" : ""
            )}
          >
            {liveMetrics?.violence_detected
              ? `VIOLENCE (${(liveMetrics.violence_confidence ?? 0).toFixed(2)})`
              : liveMetrics
              ? `Safe (${(liveMetrics.violence_confidence ?? 0).toFixed(2)})`
              : "—"}
          </div>
        </div>

        <div className="rounded-lg border border-border bg-card p-4 transition-colors hover:border-primary/20">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Activity size={14} className="text-orange-400" />
            Fall
          </div>
          <div
            className={cn(
              "mt-1 text-2xl font-bold",
              liveMetrics?.fall_detected ? "text-orange-400" : ""
            )}
          >
            {liveMetrics?.fall_detected ? "DETECTED" : liveMetrics ? "None" : "—"}
          </div>
        </div>
      </div>

      {/* Metrics chart */}
      <MetricsChart cameraId={cameraId} hours={1} />

      {/* Camera info */}
      <div className="rounded-lg border border-border bg-card p-4">
        <h4 className="text-sm font-medium text-muted-foreground mb-2">Camera Info</h4>
        <div className="grid grid-cols-2 gap-2 text-sm">
          <div>
            <span className="text-muted-foreground">Source:</span>{" "}
            <span className="font-mono break-all">{cameraData.source}</span>
          </div>
          <div>
            <span className="text-muted-foreground">Location:</span>{" "}
            {cameraData.location_name || "N/A"}
          </div>
          <div>
            <span className="text-muted-foreground">Status:</span>{" "}
            {cameraData.is_active ? "Active" : "Inactive"}
          </div>
          <div>
            <span className="text-muted-foreground">Coordinates:</span>{" "}
            {cameraData.location_lat && cameraData.location_lon
              ? `${cameraData.location_lat}, ${cameraData.location_lon}`
              : "N/A"}
          </div>
        </div>
      </div>
    </div>
  );
}

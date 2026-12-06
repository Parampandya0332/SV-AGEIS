"use client";

import { useCameras, useStartCamera, useStopCamera, useDeleteCamera } from "@/lib/queries";
import { useState } from "react";
import { CameraForm } from "./camera-form";
import { Play, Square, Trash2, Plus, ExternalLink, Film, Webcam, Radio } from "lucide-react";
import Link from "next/link";
import { cn } from "@/lib/utils";
import { useCameraStore } from "@/stores/camera-store";

function sourceBadge(source: string) {
  if (/^\d+$/.test(source.trim())) {
    return { label: `Webcam (${source})`, icon: Webcam };
  }
  if (/^(rtsp|http|https):\/\//i.test(source.trim())) {
    return { label: "Network Stream", icon: Radio };
  }
  return { label: "Video File", icon: Film };
}

export function CameraList() {
  const { data: cameras, isLoading } = useCameras();
  const startMutation = useStartCamera();
  const stopMutation = useStopCamera();
  const deleteMutation = useDeleteCamera();
  const clearFrame = useCameraStore((s) => s.clearFrame);
  const clearMetrics = useCameraStore((s) => s.clearMetrics);
  const [showForm, setShowForm] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleStart = (id: string) => {
    setErrorMsg(null);
    clearFrame(id);
    clearMetrics(id);
    startMutation.mutate(id, {
      onError: (err) => setErrorMsg(err instanceof Error ? err.message : "Failed to start camera"),
    });
  };

  const handleStop = (id: string) => {
    setErrorMsg(null);
    stopMutation.mutate(id, {
      onSuccess: () => {
        clearFrame(id);
        clearMetrics(id);
      },
      onError: (err) => setErrorMsg(err instanceof Error ? err.message : "Failed to stop camera"),
    });
  };

  const handleDelete = (id: string) => {
    setErrorMsg(null);
    deleteMutation.mutate(id, {
      onSuccess: () => {
        setConfirmDeleteId(null);
        clearFrame(id);
        clearMetrics(id);
      },
      onError: (err) => {
        setConfirmDeleteId(null);
        setErrorMsg(err instanceof Error ? err.message : "Failed to delete camera");
      },
    });
  };

  if (isLoading) {
    return (
      <div className="space-y-2">
        {[...Array(3)].map((_, i) => (
          <div key={i} className="h-16 rounded-lg bg-muted animate-pulse" />
        ))}
      </div>
    );
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold">Cameras & CCTV Video Sources</h2>
        <button
          onClick={() => setShowForm(true)}
          className="flex items-center gap-1.5 rounded border border-gray-300 bg-white px-3 py-1.5 text-sm font-medium text-black hover:bg-gray-100"
        >
          <Plus size={14} />
          Add Camera / Video
        </button>
      </div>

      {errorMsg && (
        <div className="mb-3 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-2.5 text-xs text-red-400 flex items-center justify-between">
          <span>{errorMsg}</span>
          <button onClick={() => setErrorMsg(null)} className="underline ml-4">
            Dismiss
          </button>
        </div>
      )}

      {!cameras || cameras.length === 0 ? (
        <div className="rounded-lg border border-border bg-card p-8 text-center text-muted-foreground">
          No cameras registered. Click &quot;Add Camera / Video&quot; to get started.
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          {cameras.map((camera) => {
            const badge = sourceBadge(camera.source);
            const BadgeIcon = badge.icon;
            const isConfirming = confirmDeleteId === camera.id;

            return (
              <div
                key={camera.id}
                className="flex items-center justify-between gap-4 rounded-lg border border-border bg-card px-4 py-3"
              >
                <div className="flex items-center gap-3 min-w-0">
                  <div
                    className={cn(
                      "h-2.5 w-2.5 rounded-full shrink-0",
                      camera.is_active ? "bg-emerald-500" : "bg-slate-600"
                    )}
                  />
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-sm truncate">{camera.name}</span>
                      <span className="inline-flex items-center gap-1 rounded bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                        <BadgeIcon size={10} />
                        {badge.label}
                      </span>
                    </div>
                    <div className="text-xs text-muted-foreground font-mono truncate">
                      {camera.id}
                      {camera.location_name && ` · ${camera.location_name}`}
                      {` · ${camera.source}`}
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <Link
                    href={`/cameras/${camera.id}`}
                    className="rounded p-1.5 text-muted-foreground hover:text-foreground hover:bg-muted"
                    title="View details"
                  >
                    <ExternalLink size={14} />
                  </Link>

                  {camera.is_active ? (
                    <button
                      onClick={() => handleStop(camera.id)}
                      disabled={stopMutation.isPending}
                      className="rounded p-1.5 text-orange-400 hover:bg-orange-500/20 disabled:opacity-50"
                      title="Stop camera"
                    >
                      <Square size={14} />
                    </button>
                  ) : (
                    <button
                      onClick={() => handleStart(camera.id)}
                      disabled={startMutation.isPending}
                      className="rounded p-1.5 text-emerald-400 hover:bg-emerald-500/20 disabled:opacity-50"
                      title="Start camera"
                    >
                      <Play size={14} />
                    </button>
                  )}

                  {isConfirming ? (
                    <div className="flex items-center gap-1">
                      <button
                        onClick={() => handleDelete(camera.id)}
                        disabled={deleteMutation.isPending}
                        className="rounded bg-red-600 px-2 py-1 text-[11px] font-semibold text-white hover:bg-red-700 disabled:opacity-50"
                      >
                        {deleteMutation.isPending ? "Deleting..." : "Confirm"}
                      </button>
                      <button
                        onClick={() => setConfirmDeleteId(null)}
                        className="rounded border border-border px-2 py-1 text-[11px] text-muted-foreground hover:text-foreground"
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <button
                      onClick={() => setConfirmDeleteId(camera.id)}
                      disabled={deleteMutation.isPending}
                      className="rounded p-1.5 text-red-400 hover:bg-red-500/20 disabled:opacity-50"
                      title="Delete camera"
                    >
                      <Trash2 size={14} />
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {showForm && <CameraForm onClose={() => setShowForm(false)} />}
    </div>
  );
}

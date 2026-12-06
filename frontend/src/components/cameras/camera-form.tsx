"use client";

import { useState } from "react";
import { useAvailableVideos, useCreateCamera, useUploadVideoCamera } from "@/lib/queries";
import type { CameraCreate } from "@/types/camera";
import { Film, Video, Upload, X } from "lucide-react";
import { cn } from "@/lib/utils";

interface CameraFormProps {
  onClose: () => void;
}

export function CameraForm({ onClose }: CameraFormProps) {
  const createMutation = useCreateCamera();
  const uploadMutation = useUploadVideoCamera();
  const { data: availableVideos } = useAvailableVideos();

  const [mode, setMode] = useState<"upload" | "stream">("upload");
  const [form, setForm] = useState<CameraCreate>({
    name: "",
    source: "",
    location_name: "",
  });

  const [videoName, setVideoName] = useState("");
  const [videoLocation, setVideoLocation] = useState("CCTV Footage");
  const [videoFile, setVideoFile] = useState<File | null>(null);
  const [autoStart, setAutoStart] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleStreamSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    createMutation.mutate(form, {
      onSuccess: () => onClose(),
      onError: (err) => setErrorMsg(err instanceof Error ? err.message : "Failed to add camera"),
    });
  };

  const handleUploadSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    if (!videoFile) {
      setErrorMsg("Please select a CCTV video file (.mp4, .avi, .mov, .mkv)");
      return;
    }
    const fd = new FormData();
    fd.append("name", videoName.trim() || videoFile.name.replace(/\.[^.]+$/, ""));
    if (videoLocation.trim()) fd.append("location_name", videoLocation.trim());
    fd.append("auto_start", String(autoStart));
    fd.append("file", videoFile);

    uploadMutation.mutate(fd, {
      onSuccess: () => onClose(),
      onError: (err) => setErrorMsg(err instanceof Error ? err.message : "Failed to upload video"),
    });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
      <div className="w-full max-w-lg rounded-xl border border-border bg-card p-6 shadow-2xl">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold">Add Camera / CCTV Source</h3>
          <button onClick={onClose} className="text-muted-foreground hover:text-foreground">
            <X size={18} />
          </button>
        </div>

        {/* Mode Switcher */}
        <div className="grid grid-cols-2 gap-2 p-1 rounded-lg bg-muted mb-4">
          <button
            type="button"
            onClick={() => {
              setMode("upload");
              setErrorMsg(null);
            }}
            className={cn(
              "flex items-center justify-center gap-2 rounded-md py-2 text-xs font-semibold transition-all",
              mode === "upload"
                ? "bg-background text-foreground shadow-sm"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            <Film size={14} />
            Upload CCTV Video
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("stream");
              setErrorMsg(null);
            }}
            className={cn(
              "flex items-center justify-center gap-2 rounded-md py-2 text-xs font-semibold transition-all",
              mode === "stream"
                ? "bg-background text-foreground shadow-sm"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            <Video size={14} />
            Webcam / RTSP / Path
          </button>
        </div>

        {errorMsg && (
          <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-400">
            {errorMsg}
          </div>
        )}

        {mode === "upload" ? (
          <form onSubmit={handleUploadSubmit} className="flex flex-col gap-4">
            <div>
              <label className="block text-sm font-medium mb-1">Camera / Footage Name</label>
              <input
                type="text"
                value={videoName}
                onChange={(e) => setVideoName(e.target.value)}
                className="w-full rounded border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
                placeholder="Main Gate CCTV Clip"
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-1">CCTV Video File</label>
              <label className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-border bg-background/60 p-5 cursor-pointer hover:border-blue-500/60 transition-colors">
                <Upload size={20} className="text-muted-foreground" />
                <span className="text-xs text-muted-foreground text-center">
                  {videoFile
                    ? `${videoFile.name} (${(videoFile.size / (1024 * 1024)).toFixed(2)} MB)`
                    : "Click to choose .mp4, .avi, .mov, .mkv, or .webm video"}
                </span>
                <input
                  type="file"
                  accept="video/*,.mp4,.avi,.mov,.mkv,.webm,.m4v"
                  onChange={(e) => {
                    const f = e.target.files?.[0] || null;
                    setVideoFile(f);
                    if (f && !videoName) {
                      setVideoName(f.name.replace(/\.[^.]+$/, ""));
                    }
                  }}
                  className="hidden"
                />
              </label>
            </div>

            <div>
              <label className="block text-sm font-medium mb-1">Location Name</label>
              <input
                type="text"
                value={videoLocation}
                onChange={(e) => setVideoLocation(e.target.value)}
                className="w-full rounded border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
                placeholder="Parking Lot / Corridor"
              />
            </div>

            <label className="flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
              <input
                type="checkbox"
                checked={autoStart}
                onChange={(e) => setAutoStart(e.target.checked)}
                className="rounded border-border"
              />
              Start detection immediately after upload (loops automatically)
            </label>

            <div className="flex justify-end gap-2 mt-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded px-4 py-2 text-sm text-muted-foreground hover:text-foreground"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={uploadMutation.isPending}
                className="rounded border border-gray-300 bg-black px-4 py-2 text-sm font-medium text-white hover:bg-gray-800 disabled:opacity-50"
              >
                {uploadMutation.isPending ? "Uploading..." : "Upload & Add"}
              </button>
            </div>
          </form>
        ) : (
          <form onSubmit={handleStreamSubmit} className="flex flex-col gap-4">
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                onClick={() => setForm({ ...form, name: form.name || "Laptop Webcam", source: "0" })}
                className="rounded-md border border-border bg-muted/50 px-2.5 py-1 text-[11px] hover:bg-muted"
              >
                PC Webcam (0)
              </button>
              <button
                type="button"
                onClick={() => setForm({ ...form, name: form.name || "USB Camera", source: "1" })}
                className="rounded-md border border-border bg-muted/50 px-2.5 py-1 text-[11px] hover:bg-muted"
              >
                External Webcam (1)
              </button>
              {availableVideos?.slice(0, 3).map((v) => (
                <button
                  key={v.source}
                  type="button"
                  onClick={() =>
                    setForm({
                      ...form,
                      name: form.name || v.name,
                      source: v.source,
                      location_name: form.location_name || v.folder,
                    })
                  }
                  className="rounded-md border border-border bg-muted/50 px-2.5 py-1 text-[11px] hover:bg-muted truncate max-w-[180px]"
                  title={v.source}
                >
                  {v.folder}: {v.filename}
                </button>
              ))}
            </div>

            <div>
              <label className="block text-sm font-medium mb-1">Name</label>
              <input
                type="text"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="w-full rounded border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
                placeholder="Entry Gate Camera"
                required
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-1">Source URL / Device / Video Path</label>
              <input
                type="text"
                value={form.source}
                onChange={(e) => setForm({ ...form, source: e.target.value })}
                className="w-full rounded border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
                placeholder="0 (webcam), rtsp://..., or D:\path\to\cctv.mp4"
                required
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-1">Location Name</label>
              <input
                type="text"
                value={form.location_name || ""}
                onChange={(e) => setForm({ ...form, location_name: e.target.value || null })}
                className="w-full rounded border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
                placeholder="Main Lobby"
              />
            </div>

            <div className="flex justify-end gap-2 mt-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded px-4 py-2 text-sm text-muted-foreground hover:text-foreground"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="rounded border border-gray-300 bg-black px-4 py-2 text-sm font-medium text-white hover:bg-gray-800 disabled:opacity-50"
              >
                {createMutation.isPending ? "Adding..." : "Add Camera"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}

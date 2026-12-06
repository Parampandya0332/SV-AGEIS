"use client";

import { useState } from "react";
import {
  useCameras,
  useDeleteFace,
  useKnownFaces,
  useReloadFaces,
  useUpdateFaceThreshold,
  useUploadFace,
} from "@/lib/queries";
import { useCameraStore } from "@/stores/camera-store";
import { API_URL, formatTimestamp } from "@/lib/utils";
import {
  FolderOpen,
  RefreshCw,
  Trash2,
  Upload,
  UserCheck,
  Users,
  SlidersHorizontal,
} from "lucide-react";

export default function KnownFacesPage() {
  const { data: facesData, isLoading } = useKnownFaces();
  const { data: cameras } = useCameras();
  const liveMetrics = useCameraStore((s) => s.liveMetrics);

  const reloadMutation = useReloadFaces();
  const uploadMutation = useUploadFace();
  const deleteMutation = useDeleteFace();
  const updateThreshold = useUpdateFaceThreshold();

  const [personName, setPersonName] = useState("");
  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [message, setMessage] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [draftMatchThresh, setDraftMatchThresh] = useState<number | null>(null);
  const matchThresh = draftMatchThresh ?? facesData?.match_threshold ?? 0.38;

  const liveDetections: { cameraName: string; cameraId: string; names: string[] }[] = [];
  cameras?.forEach((cam) => {
    const names = liveMetrics[cam.id]?.detected_names;
    if (cam.is_active && names && names.length > 0) {
      liveDetections.push({ cameraId: cam.id, cameraName: cam.name, names });
    }
  });

  const handleUpload = (e: React.FormEvent) => {
    e.preventDefault();
    setMessage(null);
    if (!personName.trim()) {
      setMessage({ type: "err", text: "Please enter the person's name (e.g. ved or param)." });
      return;
    }
    if (!photoFile) {
      setMessage({ type: "err", text: "Please select a clear front-facing photo." });
      return;
    }

    const fd = new FormData();
    fd.append("name", personName.trim());
    fd.append("file", photoFile);

    uploadMutation.mutate(fd, {
      onSuccess: (res) => {
        setMessage({ type: "ok", text: res.message });
        setPersonName("");
        setPhotoFile(null);
      },
      onError: (err) => {
        setMessage({
          type: "err",
          text: err instanceof Error ? err.message : "Failed to register face photo",
        });
      },
    });
  };

  const handleDelete = (name: string) => {
    setMessage(null);
    deleteMutation.mutate(name, {
      onSuccess: () => setMessage({ type: "ok", text: `Removed '${name}' from known faces.` }),
      onError: (err) =>
        setMessage({ type: "err", text: err instanceof Error ? err.message : "Failed to delete" }),
    });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-3">
            <span className="p-2 bg-emerald-500/10 rounded-xl text-emerald-400">
              <Users size={22} />
            </span>
            Known Faces & Person Recognition
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Save photos named after a person (e.g. <code className="font-mono">ved.jpg</code>,{" "}
            <code className="font-mono">param.jpg</code>) in the watched folder or upload below to detect them live.
          </p>
        </div>

        <button
          onClick={() => reloadMutation.mutate()}
          disabled={reloadMutation.isPending}
          className="flex items-center gap-2 rounded-lg border border-border bg-card px-3 py-2 text-xs font-semibold hover:bg-muted disabled:opacity-50"
        >
          <RefreshCw size={14} className={reloadMutation.isPending ? "animate-spin" : ""} />
          Rescan Folder
        </button>
      </div>

      {/* Live Detections Strip */}
      {liveDetections.length > 0 && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/15 p-4 flex flex-wrap items-center gap-3">
          <UserCheck size={18} className="text-emerald-400 shrink-0" />
          <div className="flex flex-wrap gap-2">
            {liveDetections.map((d) => (
              <span
                key={d.cameraId}
                className="rounded-full bg-emerald-500/20 border border-emerald-400/30 px-3 py-1 text-xs font-bold text-white"
              >
                {d.names.length === 1
                  ? `${d.names[0]} is detected`
                  : `${d.names.join(", ")} are detected`}{" "}
                <span className="font-normal text-emerald-200">({d.cameraName})</span>
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Watched Folder & Sensitivity */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 rounded-xl border border-border bg-card p-4 flex items-start gap-3">
          <FolderOpen size={18} className="text-blue-400 mt-0.5 shrink-0" />
          <div className="min-w-0">
            <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
              Watched Known Faces Folder
            </div>
            <div className="mt-1 font-mono text-xs text-foreground break-all">
              {facesData?.folder_path || "Loading..."}
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              Any <code className="font-mono">.jpg/.png</code> saved directly in this folder (e.g.{" "}
              <code className="font-mono">ved.jpg</code>) or in a subfolder (<code className="font-mono">ved/1.jpg</code>)
              is automatically loaded within 2 seconds.
            </p>
          </div>
        </div>

        <div className="rounded-xl border border-border bg-card p-4">
          <div className="flex items-center gap-2 text-xs font-semibold text-muted-foreground uppercase tracking-wider">
            <SlidersHorizontal size={14} className="text-emerald-400" />
            Face Match Threshold
          </div>
          <div className="mt-3 flex items-center gap-3">
            <input
              type="range"
              min="0.25"
              max="0.70"
              step="0.02"
              value={matchThresh}
              onChange={(e) => setDraftMatchThresh(parseFloat(e.target.value))}
              onMouseUp={(e) =>
                updateThreshold.mutate(parseFloat((e.target as HTMLInputElement).value), {
                  onSuccess: () => setDraftMatchThresh(null),
                })
              }
              onTouchEnd={(e) =>
                updateThreshold.mutate(parseFloat((e.target as HTMLInputElement).value), {
                  onSuccess: () => setDraftMatchThresh(null),
                })
              }
              className="flex-1 accent-emerald-500 cursor-pointer"
            />
            <span className="font-mono text-sm font-bold w-10 text-right">
              {matchThresh.toFixed(2)}
            </span>
          </div>
          <p className="mt-1 text-[11px] text-muted-foreground">
            Lower = easier match (may false-match); Higher = stricter match (default 0.38).
          </p>
        </div>
      </div>

      {/* Upload Person Form */}
      <form
        onSubmit={handleUpload}
        className="rounded-xl border border-border bg-card p-5 space-y-4"
      >
        <h2 className="text-sm font-semibold">Add Person Photo</h2>

        {message && (
          <div
            className={`rounded-lg px-3 py-2 text-xs border ${
              message.type === "ok"
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-red-500/30 bg-red-500/10 text-red-400"
            }`}
          >
            {message.text}
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1">
              Person Name
            </label>
            <input
              type="text"
              value={personName}
              onChange={(e) => setPersonName(e.target.value)}
              placeholder="e.g. Ved or Param"
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:border-emerald-500"
              required
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-muted-foreground mb-1">
              Face Photo (.jpg / .png)
            </label>
            <input
              type="file"
              accept=".jpg,.jpeg,.png,.bmp,.webp,image/*"
              onChange={(e) => setPhotoFile(e.target.files?.[0] || null)}
              className="w-full rounded-lg border border-border bg-background px-3 py-1.5 text-xs file:mr-3 file:rounded file:border-0 file:bg-muted file:px-2.5 file:py-1 file:text-xs file:font-semibold"
              required
            />
          </div>

          <button
            type="submit"
            disabled={uploadMutation.isPending}
            className="flex items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
          >
            <Upload size={14} />
            {uploadMutation.isPending ? "Registering..." : "Save & Register Face"}
          </button>
        </div>
      </form>

      {/* Registered Persons Grid */}
      <div className="space-y-3">
        <h2 className="text-sm font-semibold text-muted-foreground">
          Registered Persons ({facesData?.total_persons ?? 0})
        </h2>

        {isLoading ? (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {[...Array(4)].map((_, i) => (
              <div key={i} className="h-36 rounded-xl bg-muted animate-pulse" />
            ))}
          </div>
        ) : !facesData || facesData.persons.length === 0 ? (
          <div className="rounded-xl border border-border bg-card p-8 text-center text-sm text-muted-foreground">
            No known faces registered yet. Upload a photo above or drop{" "}
            <code className="font-mono">param.jpg</code> / <code className="font-mono">ved.jpg</code> into{" "}
            <code className="font-mono">{facesData?.folder_path || "known_faces"}</code>.
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
            {facesData.persons.map((person) => {
              const firstFile = person.files[0];
              return (
                <div
                  key={person.name}
                  className="rounded-xl border border-border bg-card overflow-hidden flex flex-col"
                >
                  <div className="aspect-square bg-neutral-900 overflow-hidden">
                    {firstFile ? (
                      /* eslint-disable-next-line @next/next/no-img-element */
                      <img
                        src={`${API_URL}/api/faces/photo/${firstFile}`}
                        alt={person.name}
                        className="w-full h-full object-cover"
                      />
                    ) : null}
                  </div>
                  <div className="p-3 flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-semibold text-sm truncate">{person.name}</div>
                      <div className="text-[11px] text-muted-foreground">
                        {person.photo_count} photo{person.photo_count === 1 ? "" : "s"}
                      </div>
                    </div>
                    <button
                      onClick={() => handleDelete(person.name)}
                      disabled={deleteMutation.isPending}
                      className="rounded p-1.5 text-red-400 hover:bg-red-500/20 disabled:opacity-50"
                      title={`Remove ${person.name}`}
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Recent Sightings Log */}
      <div className="rounded-xl border border-border bg-card p-5 space-y-3">
        <h2 className="text-sm font-semibold">Recent Person Sightings</h2>
        {!facesData?.sightings || facesData.sightings.length === 0 ? (
          <p className="text-xs text-muted-foreground">
            No known persons spotted on active cameras yet.
          </p>
        ) : (
          <div className="divide-y divide-border">
            {facesData.sightings.map((s, idx) => (
              <div key={`${s.camera_id}-${s.name}-${idx}`} className="py-2 flex items-center justify-between text-xs">
                <div className="flex items-center gap-2">
                  <span className="h-2 w-2 rounded-full bg-emerald-500" />
                  <span className="font-bold text-foreground">{s.name} is detected</span>
                  <span className="text-muted-foreground font-mono">on {s.camera_id}</span>
                </div>
                <div className="flex items-center gap-3 text-muted-foreground font-mono">
                  <span>conf: {s.confidence.toFixed(2)}</span>
                  <span>{formatTimestamp(s.timestamp)}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

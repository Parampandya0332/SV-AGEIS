"use client";

import { useThresholds, useUpdateThreshold } from "@/lib/queries";
import { useState } from "react";
import { Pencil, Save, X } from "lucide-react";
import type { ThresholdConfig } from "@/types/threshold";

export function ThresholdTable() {
  const { data: thresholds, isLoading } = useThresholds();
  const updateMutation = useUpdateThreshold();
  const [editingCameraId, setEditingCameraId] = useState<string | null>(null);
  const [editForm, setEditForm] = useState<Partial<ThresholdConfig>>({});
  const [saveError, setSaveError] = useState<string | null>(null);

  if (isLoading) {
    return (
      <div className="space-y-2">
        {[...Array(3)].map((_, i) => (
          <div key={i} className="h-12 rounded bg-muted animate-pulse" />
        ))}
      </div>
    );
  }

  if (!thresholds || thresholds.length === 0) {
    return (
      <div className="rounded-lg border border-border bg-card p-8 text-center text-muted-foreground">
        No cameras registered. Add a camera to set thresholds.
      </div>
    );
  }

  const handleEdit = (threshold: ThresholdConfig) => {
    setEditingCameraId(threshold.camera_id);
    setEditForm({
      person_count_warn: threshold.person_count_warn,
      person_count_danger: threshold.person_count_danger,
      brightness_warn: threshold.brightness_warn,
      violence_threshold: threshold.violence_threshold,
      fall_threshold: threshold.fall_threshold,
      time_bucket: threshold.time_bucket,
    });
  };

  const handleSave = (cameraId: string) => {
    setSaveError(null);
    updateMutation.mutate(
      { cameraId, data: editForm },
      {
        onSuccess: () => setEditingCameraId(null),
        onError: (err) => setSaveError(err instanceof Error ? err.message : "Failed to update thresholds"),
      }
    );
  };

  const handleCancel = () => {
    setEditingCameraId(null);
    setEditForm({});
  };

  return (
    <div className="space-y-3">
      {saveError && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-2 text-xs text-red-400">
          {saveError}
        </div>
      )}
      <div className="rounded-xl border border-border bg-card overflow-hidden shadow-sm">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border bg-muted/50 text-left text-muted-foreground">
              <th className="py-4 px-6 font-semibold uppercase tracking-wider text-[10px]">Camera ID</th>
              <th className="py-4 px-4 font-semibold uppercase tracking-wider text-[10px]">Time Bucket</th>
              <th className="py-4 px-4 font-semibold uppercase tracking-wider text-[10px]">People Warn</th>
              <th className="py-4 px-4 font-semibold uppercase tracking-wider text-[10px]">People Extreme</th>
              <th className="py-4 px-4 font-semibold uppercase tracking-wider text-[10px]">Min Brightness</th>
              <th className="py-4 px-4 font-semibold uppercase tracking-wider text-[10px]">Violence Sens</th>
              <th className="py-4 px-4 font-semibold uppercase tracking-wider text-[10px]">Fall Sens</th>
              <th className="py-4 px-6 font-semibold uppercase tracking-wider text-[10px] text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {thresholds.map((threshold) => {
              const isEditing = editingCameraId === threshold.camera_id;

              return (
                <tr 
                  key={threshold.camera_id} 
                  className={`group transition-colors ${
                    isEditing ? "bg-primary/5" : "hover:bg-muted/30"
                  }`}
                >
                  <td className="py-4 px-6">
                    <div className="flex items-center gap-2">
                      <div className={`w-2 h-2 rounded-full ${threshold.camera_id.includes("CAM") ? "bg-emerald-500" : "bg-blue-500"}`} />
                      <span className="font-mono text-xs font-semibold">{threshold.camera_id}</span>
                    </div>
                  </td>
                  
                  <td className="py-4 px-4">
                    {isEditing ? (
                      <select
                        value={editForm.time_bucket ?? threshold.time_bucket}
                        onChange={(e) => setEditForm({ ...editForm, time_bucket: e.target.value })}
                        className="w-full rounded border border-border bg-background px-2 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-primary/20"
                      >
                        <option value="morning">morning</option>
                        <option value="afternoon">afternoon</option>
                        <option value="evening">evening</option>
                        <option value="night">night</option>
                      </select>
                    ) : (
                      <span className="inline-flex items-center rounded-md bg-secondary px-2 py-0.5 text-[10px] font-bold uppercase tracking-tight text-secondary-foreground">
                        {threshold.time_bucket}
                      </span>
                    )}
                  </td>

                  {isEditing ? (
                    <>
                      <td className="py-4 px-4">
                        <input
                          type="number"
                          value={editForm.person_count_warn ?? threshold.person_count_warn}
                          onChange={(e) =>
                            setEditForm({ ...editForm, person_count_warn: parseInt(e.target.value) || 0 })
                          }
                          className="w-20 rounded border border-border bg-background px-2 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-primary/20"
                        />
                      </td>
                      <td className="py-4 px-4">
                        <input
                          type="number"
                          value={editForm.person_count_danger ?? threshold.person_count_danger}
                          onChange={(e) =>
                            setEditForm({ ...editForm, person_count_danger: parseInt(e.target.value) || 0 })
                          }
                          className="w-20 rounded border border-border bg-background px-2 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-primary/20"
                        />
                      </td>
                      <td className="py-4 px-4">
                        <input
                          type="number"
                          step="0.1"
                          value={editForm.brightness_warn ?? threshold.brightness_warn}
                          onChange={(e) =>
                            setEditForm({ ...editForm, brightness_warn: parseFloat(e.target.value) || 0 })
                          }
                          className="w-20 rounded border border-border bg-background px-2 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-primary/20"
                        />
                      </td>
                      <td className="py-4 px-4">
                        <input
                          type="number"
                          step="0.05"
                          min="0.1"
                          max="0.99"
                          value={editForm.violence_threshold ?? threshold.violence_threshold}
                          onChange={(e) =>
                            setEditForm({ ...editForm, violence_threshold: parseFloat(e.target.value) || 0.82 })
                          }
                          className="w-20 rounded border border-border bg-background px-2 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-primary/20"
                        />
                      </td>
                      <td className="py-4 px-4">
                        <input
                          type="number"
                          step="0.05"
                          min="0.1"
                          max="0.99"
                          value={editForm.fall_threshold ?? threshold.fall_threshold}
                          onChange={(e) =>
                            setEditForm({ ...editForm, fall_threshold: parseFloat(e.target.value) || 0.5 })
                          }
                          className="w-20 rounded border border-border bg-background px-2 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-primary/20"
                        />
                      </td>
                      <td className="py-4 px-6 text-right">
                        <div className="flex justify-end gap-2">
                          <button
                            onClick={() => handleSave(threshold.camera_id)}
                            disabled={updateMutation.isPending}
                            className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-600 transition-colors shadow-sm disabled:opacity-50 flex items-center gap-1.5"
                          >
                            <Save size={14} />
                            Save
                          </button>
                          <button
                            onClick={handleCancel}
                            className="rounded-lg border border-border bg-background px-3 py-1.5 text-xs font-semibold hover:bg-muted transition-colors flex items-center gap-1.5"
                          >
                            <X size={14} />
                            Cancel
                          </button>
                        </div>
                      </td>
                    </>
                  ) : (
                    <>
                      <td className="py-4 px-4">
                        <span className="font-mono font-bold text-amber-500">{threshold.person_count_warn}</span>
                      </td>
                      <td className="py-4 px-4">
                        <span className="font-mono font-bold text-rose-500">{threshold.person_count_danger}</span>
                      </td>
                      <td className="py-4 px-4 font-mono font-medium opacity-80">{threshold.brightness_warn}</td>
                      <td className="py-4 px-4 font-mono font-bold text-red-400">{threshold.violence_threshold}</td>
                      <td className="py-4 px-4 font-mono font-bold text-orange-400">{threshold.fall_threshold}</td>
                      <td className="py-4 px-6 text-right">
                        <button
                          onClick={() => handleEdit(threshold)}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-background px-3 py-1.5 text-xs font-semibold hover:bg-muted text-muted-foreground hover:text-foreground transition-all shadow-sm"
                        >
                          <Pencil size={14} />
                          Edit
                        </button>
                      </td>
                    </>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
    </div>
  );
}

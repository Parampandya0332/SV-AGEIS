"use client";

import { ThresholdTable } from "@/components/thresholds/threshold-table";
import { SlidersHorizontal } from "lucide-react";

export default function ThresholdsPage() {
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-3">
            <span className="p-2 bg-indigo-500/10 rounded-xl text-indigo-400">
              <SlidersHorizontal size={22} />
            </span>
            Detection Thresholds
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Adjust crowd, lighting and activity thresholds for each camera.
          </p>
        </div>
      </div>

      <div className="rounded-xl border border-indigo-500/20 bg-indigo-500/5 p-4 text-sm text-indigo-300 flex items-start gap-3">
        <SlidersHorizontal size={16} className="mt-0.5 shrink-0" />
        <p>
          Values shown for cameras without a saved config are <strong>auto-computed</strong> from historical baselines.
          Click <strong>Edit</strong> on any row to override them permanently for that camera.
        </p>
      </div>

      <ThresholdTable />
    </div>
  );
}

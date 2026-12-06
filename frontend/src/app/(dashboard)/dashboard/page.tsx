"use client";

import { useState } from "react";
import { StatsCards } from "@/components/dashboard/stats-cards";
import { CameraGrid } from "@/components/dashboard/camera-grid";
import { AlertFeed } from "@/components/dashboard/alert-feed";
import { cn, formatRiskHour } from "@/lib/utils";
import { useCameras, useRiskTrends } from "@/lib/queries";
import { useCameraStore } from "@/stores/camera-store";
import { ArrowUpRight, BrainCircuit, Maximize2, Minimize2, UserCheck, Video } from "lucide-react";
import Link from "next/link";

export default function DashboardPage() {
  const [isCommandMode, setIsCommandMode] = useState(false);

  return (
    <div className="flex flex-col gap-6">
      <div className="overview-heading">
        <h1>{isCommandMode ? "Command mode" : "Monitoring overview"}</h1>
        <div className="flex flex-wrap gap-2">
          {!isCommandMode && (
            <Link href="/cameras" className="overview-action overview-action-primary">
              <Video size={16} aria-hidden="true" /> Manage cameras
            </Link>
          )}
          <button
            type="button"
            onClick={() => setIsCommandMode((enabled) => !enabled)}
            className="overview-action overview-action-secondary"
          >
            {isCommandMode ? <Minimize2 size={16} aria-hidden="true" /> : <Maximize2 size={16} aria-hidden="true" />}
            {isCommandMode ? "Exit command mode" : "Command mode"}
          </button>
        </div>
      </div>

      {!isCommandMode && (
        <>
          <StatsCards />
          <RiskPulse />
          <DetectedPersonsBanner />
        </>
      )}

      <div className={cn(
        "grid gap-6 transition-all duration-500",
        isCommandMode ? "grid-cols-1" : "grid-cols-1 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]"
      )}>
        {/* Camera feeds */}
        <section className="min-w-0">
          <div className="overview-section">
            <h2>Camera feeds</h2>
            <Link href="/cameras">All cameras <ArrowUpRight size={14} aria-hidden="true" /></Link>
          </div>
          <CameraGrid layout={isCommandMode ? "command" : "dashboard"} />
        </section>

        {/* Alert feed - Hidden or side-docked in command mode */}
        {!isCommandMode && (
          <section className="min-w-0">
            <div className="overview-section">
              <h2>Recent alerts</h2>
              <Link href="/alerts">Alert history <ArrowUpRight size={14} aria-hidden="true" /></Link>
            </div>
            <AlertFeed />
          </section>
        )}
      </div>
    </div>
  );
}

function RiskPulse() {
  const { data: risk } = useRiskTrends();
  if (!risk?.risk_scores.length) return null;

  return (
    <div className="flex items-center gap-4 p-4 rounded-xl border border-indigo-500/20 bg-indigo-500/5 backdrop-blur-sm">
      <div className="p-2 bg-indigo-500 rounded-lg text-white">
        <BrainCircuit size={18} />
      </div>
      <div className="flex-1">
        <Link href="/analytics" className="text-sm font-semibold text-foreground hover:underline">
          Historical risk (last 7 days)
        </Link>
        <p className="text-xs text-muted-foreground">
          Level <span className="font-bold capitalize text-indigo-700 dark:text-indigo-300">{risk.risk_level}</span>
          {risk.peak_risk_hour !== null && ` · Highest-scoring hour ${formatRiskHour(risk.peak_risk_hour)}`}
        </p>
      </div>
    </div>
  );
}

function DetectedPersonsBanner() {
  const { data: cameras } = useCameras();
  const liveMetrics = useCameraStore((s) => s.liveMetrics);

  const detections: { cameraId: string; cameraName: string; names: string[] }[] = [];
  cameras?.forEach((cam) => {
    const names = liveMetrics[cam.id]?.detected_names;
    if (cam.is_active && names && names.length > 0) {
      detections.push({ cameraId: cam.id, cameraName: cam.name, names });
    }
  });

  if (detections.length === 0) return null;

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-300 bg-emerald-50 p-4 dark:border-emerald-800 dark:bg-emerald-950">
      <div className="flex min-w-0 items-center gap-3">
        <div className="shrink-0 rounded-lg bg-emerald-700 p-2 text-white">
          <UserCheck size={18} aria-hidden="true" />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {detections.map((d) => (
            <Link
              key={d.cameraId}
              href={`/cameras/${d.cameraId}`}
              className="inline-flex max-w-full flex-wrap items-center gap-x-1.5 rounded-lg border border-emerald-300 bg-emerald-100 px-3 py-1 text-xs font-semibold text-emerald-950 hover:bg-emerald-200 dark:border-emerald-700 dark:bg-emerald-900 dark:text-emerald-100 dark:hover:bg-emerald-800"
            >
              <span>
                {d.names.length === 1
                  ? `${d.names[0]} is detected`
                  : `${d.names.join(", ")} are detected`}
              </span>
              <span className="font-medium text-emerald-900 dark:text-emerald-200">
                on {d.cameraName}
              </span>
            </Link>
          ))}
        </div>
      </div>
      <Link href="/faces" className="text-xs font-semibold text-emerald-900 underline underline-offset-2 dark:text-emerald-100">
        Known Faces &rarr;
      </Link>
    </div>
  );
}

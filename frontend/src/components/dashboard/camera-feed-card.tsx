"use client";

import { useCameraStore } from "@/stores/camera-store";
import { CameraPreview } from "@/components/cameras/camera-preview";
import { cn, severityDot } from "@/lib/utils";
import Link from "next/link";

interface CameraFeedCardProps {
  cameraId: string;
  cameraName: string;
  isActive: boolean;
}

export function CameraFeedCard({ cameraId, cameraName, isActive }: CameraFeedCardProps) {
  const metrics = useCameraStore((s) => s.liveMetrics[cameraId]);
  const hasFrame = useCameraStore((s) => Boolean(s.frames[cameraId]));
  const quality = useCameraStore((s) => s.streamQuality[cameraId] || "medium");
  const setQuality = useCameraStore((s) => s.setStreamQuality);

  const personCount = metrics?.person_count ?? 0;
  const lightingStatus = metrics?.lighting_status ?? "Unknown";
  const violenceDetected = metrics?.violence_detected ?? false;
  const fallDetected = metrics?.fall_detected ?? false;
  const harassmentDetected = metrics?.harassment_detected ?? false;
  const detectedNames = metrics?.detected_names ?? [];
  
  const severityLevel = (violenceDetected || fallDetected || harassmentDetected) ? "red" : personCount > 20 ? "orange" : "";

  return (
    <div className="group relative">
      <Link href={`/cameras/${cameraId}`}>
        <div
          className={cn(
            "hover-lift relative rounded-xl border border-border bg-card overflow-hidden transition-all duration-300 hover:border-neutral-400 cursor-pointer focus-within:ring-2 focus-within:ring-primary focus-within:ring-offset-2 outline-none",
            !isActive && "opacity-40",
            severityLevel === "red" && "animate-panic border-red-500/50"
          )}
        >
          {/* Video feed or placeholder */}
          <div className="relative aspect-video bg-neutral-900 flex items-center justify-center overflow-hidden">
            {isActive && hasFrame ? (
              <>
                <CameraPreview cameraId={cameraId} name={cameraName} />
                
                {/* LIVE dot */}
                <div className="absolute top-2 right-2 flex items-center gap-1 bg-black/50 backdrop-blur-sm rounded-full px-2 py-0.5 pointer-events-none">
                  <span className="h-1.5 w-1.5 rounded-full bg-red-500 animate-pulse-dot" />
                  <span className="text-[9px] font-semibold text-white tracking-wider uppercase">LIVE</span>
                </div>
              </>
            ) : isActive ? (
              <span className="text-neutral-500 text-xs font-mono tracking-wide">
                Connecting...
              </span>
            ) : (
              <span className="text-neutral-500 text-xs uppercase tracking-widest">
                Offline
              </span>
            )}
          </div>

          <div className="absolute top-2.5 left-2.5 right-14 flex items-center gap-1.5 pointer-events-none">
            {severityLevel && <span className={`severity-dot ${severityDot(severityLevel)}`} />}
            <span className="truncate rounded bg-black/55 px-1.5 py-0.5 text-[11px] font-semibold text-white">{cameraName}</span>
          </div>

          {/* Bottom bar with metrics */}
          <div className="flex flex-wrap items-center gap-3 px-3 py-2 text-[11px] text-neutral-400 border-t border-border">
            <span className="font-mono">{personCount} ppl</span>
            <span>{lightingStatus}</span>
            {detectedNames.length > 0 && (
              <span className="font-medium text-emerald-800 dark:text-emerald-300">
                {detectedNames.length === 1
                  ? `${detectedNames[0]} is detected`
                  : `${detectedNames.join(", ")} detected`}
              </span>
            )}
            {violenceDetected && (
              <span className="text-red-600 font-bold text-xs tracking-tight animate-pulse-fast uppercase">Violence</span>
            )}
            {fallDetected && (
              <span className="text-orange-500 font-bold text-xs tracking-tight animate-pulse uppercase">Fall Detected</span>
            )}
            {harassmentDetected && (
              <span className="text-pink-500 font-bold text-xs tracking-tight animate-pulse uppercase">Harassment</span>
            )}
          </div>
        </div>
      </Link>

      {/* Quality Selector (Absolute floating overlay for interaction) */}
      {isActive && (
        <div className="absolute bottom-11 right-2 z-10 transition-opacity">
          <select
            value={quality}
            onChange={(e) => {
              e.preventDefault();
              e.stopPropagation();
              setQuality(cameraId, e.target.value as "low" | "medium" | "high");
            }}
            onClick={(e) => e.stopPropagation()}
            className="bg-black/70 backdrop-blur-md border border-white/10 text-[9px] text-white/80 rounded-md px-1 py-0.5 outline-none hover:bg-black/90 cursor-pointer uppercase font-mono tracking-tighter"
          >
            <option value="low">Low</option>
            <option value="medium">Med</option>
            <option value="high">High</option>
          </select>
        </div>
      )}
    </div>
  );
}

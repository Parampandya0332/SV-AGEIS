"use client";

import { useCameras } from "@/lib/queries";
import { cn } from "@/lib/utils";
import { CameraFeedCard } from "./camera-feed-card";
interface CameraGridProps {
  layout?: "dashboard" | "command";
}

export function CameraGrid({ layout = "dashboard" }: CameraGridProps) {
  const { data: cameras, isLoading } = useCameras();

  if (isLoading) {
    return (
      <div className={cn(
        "grid gap-3",
        layout === "command" ? "grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" : "grid-cols-1 sm:grid-cols-2"
      )}>
        {[...Array(layout === "command" ? 8 : 4)].map((_, i) => (
          <div key={i} className="aspect-video rounded-lg bg-muted animate-pulse" />
        ))}
      </div>
    );
  }

  if (!cameras || cameras.length === 0) {
    return (
      <div className="rounded-lg border border-border bg-card p-8 text-center text-muted-foreground">
        No cameras registered. Add cameras to start monitoring.
      </div>
    );
  }

  return (
    <div className={cn(
      "grid gap-3",
      layout === "command" ? "grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-6" : "grid-cols-1 sm:grid-cols-2"
    )}>
      {cameras.map((camera) => (
        <CameraFeedCard
          key={camera.id}
          cameraId={camera.id}
          cameraName={camera.name}
          isActive={camera.is_active}
        />
      ))}
    </div>
  );
}

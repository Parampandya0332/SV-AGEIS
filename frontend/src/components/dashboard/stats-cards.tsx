"use client";

import { useStats } from "@/lib/queries";
import { Camera, Bell, Clock, AlertTriangle } from "lucide-react";

export function StatsCards() {
  const { data: stats, isLoading } = useStats();

  if (isLoading) {
    return (
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[...Array(4)].map((_, i) => (
          <div key={i} className="rounded-lg border border-border bg-card p-4 animate-pulse">
            <div className="h-4 w-20 bg-muted rounded mb-2" />
            <div className="h-8 w-12 bg-muted rounded" />
          </div>
        ))}
      </div>
    );
  }

  const cards = [
    {
      label: "Total cameras",
      value: stats?.total_cameras,
      icon: Camera,
      color: "text-sky-700 dark:text-sky-300",
    },
    {
      label: "Active alerts",
      value: stats?.active_alerts,
      icon: Bell,
      color: "text-orange-700 dark:text-orange-300",
    },
    {
      label: "Needs review",
      value: stats?.pending_validation,
      icon: Clock,
      color: "text-amber-700 dark:text-amber-300",
    },
    {
      label: "Critical alerts",
      value: stats ? (stats.alerts_by_severity?.red ?? 0) : undefined,
      icon: AlertTriangle,
      color: "text-red-700 dark:text-red-300",
    },
  ];

  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {cards.map((card) => (
        <div
          key={card.label}
          className="flex flex-col gap-2 rounded-xl border border-border bg-card p-3 sm:p-4"
        >
          <div className="flex items-center gap-2 text-xs font-semibold text-muted-foreground sm:text-sm">
            <card.icon size={17} className={`shrink-0 ${card.color}`} aria-hidden="true" />
            {card.label}
          </div>
          <div className="text-3xl font-semibold tracking-tight tabular-nums">{card.value ?? "—"}</div>
        </div>
      ))}
    </div>
  );
}

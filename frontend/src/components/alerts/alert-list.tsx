"use client";

import { useAlerts, useValidateAlert, useDismissAlert } from "@/lib/queries";
import { useState } from "react";
import { SeverityBadge, StatusBadge } from "@/components/shared/severity-badge";
import { formatTimestamp } from "@/lib/utils";
import { Check, X, Filter, ExternalLink } from "lucide-react";
import Link from "next/link";

export function AlertList() {
  const [severityFilter, setSeverityFilter] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const { data: alerts, isLoading } = useAlerts({
    severity: severityFilter || undefined,
    status: statusFilter || undefined,
  });
  const validateMutation = useValidateAlert();
  const dismissMutation = useDismissAlert();

  if (isLoading) {
    return (
      <div className="space-y-2">
        {[...new Array(5)].map((_, i) => (
          <div key={`alert-skeleton-${i}`} className="h-20 rounded-lg bg-muted animate-pulse" />
        ))}
      </div>
    );
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold">Alerts</h2>
      </div>

      {/* Filters */}
      <div className="flex items-center gap-3 mb-4">
        <Filter size={14} className="text-muted-foreground" />
        <select
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value)}
          className="rounded border border-border bg-background px-2 py-1 text-sm"
        >
          <option value="">All Severities</option>
          <option value="red">Red</option>
          <option value="orange">Orange</option>
          <option value="yellow">Yellow</option>
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded border border-border bg-background px-2 py-1 text-sm"
        >
          <option value="">All Statuses</option>
          <option value="pending_validation">Pending</option>
          <option value="validated">Validated</option>
          <option value="dismissed">Dismissed</option>
        </select>
      </div>

      {!alerts || alerts.length === 0 ? (
        <div className="rounded-lg border border-border bg-card p-8 text-center text-muted-foreground">
          No alerts found
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          {alerts.map((alert) => (
            <div
              key={alert.id}
              className="flex items-start justify-between rounded-lg border border-border bg-card p-4 hover:border-indigo-500/50 transition-colors group"
            >
              <Link href={`/alerts/${alert.id}`} className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-1">
                  <SeverityBadge severity={alert.severity} />
                  <StatusBadge status={alert.status} />
                  <span className="text-xs font-mono text-muted-foreground">
                    {alert.id}
                  </span>
                  <ExternalLink size={10} className="text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity" />
                </div>
                <p className="text-sm font-medium text-foreground group-hover:text-indigo-400 transition-colors">{alert.description}</p>
                <div className="flex items-center gap-3 mt-1 text-xs text-muted-foreground">
                  <span>{alert.camera_id}</span>
                  <span className="capitalize">{alert.category.replace("_", " ")}</span>
                  <span>{formatTimestamp(alert.timestamp)}</span>
                </div>
                {alert.dispatched_service && (
                  <p className="text-xs text-emerald-400 mt-1 font-medium">
                    Routed to: {alert.dispatched_service}
                  </p>
                )}
                {alert.gemma_rationale && (
                  <div className="mt-2 text-xs border-l-2 border-indigo-500/50 pl-2 py-0.5 bg-indigo-500/5 rounded-r">
                    <span className="text-indigo-400 font-semibold italic">AI Insight: </span>
                    <span className="text-muted-foreground">
                      {alert.gemma_rationale}
                    </span>
                  </div>
                )}
              </Link>

              {alert.status === "pending_validation" && (
                <div className="flex gap-1 shrink-0 ml-3">
                  <button
                    onClick={() =>
                      validateMutation.mutate({
                        id: alert.id,
                        data: { operator_id: "web-operator" },
                      })
                    }
                    className="flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                    disabled={validateMutation.isPending}
                  >
                    <Check size={12} />
                    Validate
                  </button>
                  <button
                    onClick={() =>
                      dismissMutation.mutate({
                        id: alert.id,
                        data: { operator_id: "web-operator" },
                      })
                    }
                    className="flex items-center gap-1 rounded bg-slate-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-slate-700 disabled:opacity-50"
                    disabled={dismissMutation.isPending}
                  >
                    <X size={12} />
                    Dismiss
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

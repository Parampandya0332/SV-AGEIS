"use client";

import { useAlertStore } from "@/stores/alert-store";
import { SeverityBadge } from "@/components/shared/severity-badge";
import { cn, formatTimestamp } from "@/lib/utils";
import { useValidateAlert, useDismissAlert } from "@/lib/queries";
import { Check, X } from "lucide-react";

export function AlertFeed() {
  const alerts = useAlertStore((s) => s.alerts);
  const validateMutation = useValidateAlert();
  const dismissMutation = useDismissAlert();

  if (alerts.length === 0) {
    return (
      <div className="rounded-lg border border-border bg-card p-6 text-center text-muted-foreground">
        No active alerts
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-2 max-h-[600px] overflow-y-auto">
      {alerts.slice(0, 20).map((alert) => (
        <div
          key={alert.id}
          className={cn(
            "slide-in rounded-lg border border-border bg-card p-3",
            alert.severity === "red" && "flash-red"
          )}
        >
          <div className="flex items-start justify-between gap-2">
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 mb-1">
                <SeverityBadge severity={alert.severity} />
                <span className="text-xs font-mono text-muted-foreground">
                  {alert.id}
                </span>
              </div>
              <p className="text-sm text-foreground truncate">
                {alert.description}
              </p>
              <p className="text-xs text-muted-foreground mt-1">
                {alert.camera_id} &middot; {formatTimestamp(alert.timestamp)}
              </p>
            </div>

            {alert.status === "pending_validation" && (
              <div className="flex gap-1 shrink-0">
                <button
                  onClick={() =>
                    validateMutation.mutate({
                      id: alert.id,
                      data: { operator_id: "web-operator" },
                    })
                  }
                  className="rounded p-1.5 text-emerald-400 hover:bg-emerald-500/20 transition-colors"
                  title="Validate alert"
                >
                  <Check size={14} />
                </button>
                <button
                  onClick={() =>
                    dismissMutation.mutate({
                      id: alert.id,
                      data: { operator_id: "web-operator" },
                    })
                  }
                  className="rounded p-1.5 text-red-400 hover:bg-red-500/20 transition-colors"
                  title="Dismiss alert"
                >
                  <X size={14} />
                </button>
              </div>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

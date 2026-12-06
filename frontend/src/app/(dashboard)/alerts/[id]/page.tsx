"use client";

import { useAlert, useValidateAlert, useDismissAlert, useAnalyzeAlert, useAlertAction } from "@/lib/queries";
import { useParams, useRouter } from "next/navigation";
import { SeverityBadge, StatusBadge } from "@/components/shared/severity-badge";
import { ArrowLeft, Check, X, BrainCircuit, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { formatTimestamp } from "@/lib/utils";

interface ElevatedMetricValue {
  level?: string;
  value?: number | string | boolean;
}

function metricColor(level: string | undefined): string {
  if (level === "danger") return "text-red-400";
  if (level === "warning") return "text-orange-400";
  return "text-emerald-400";
}

export default function AlertDetailPage() {
  const params = useParams();
  const router = useRouter();
  const alertId = params.id as string;
  const { data: alert, isLoading } = useAlert(alertId);
  const validateMutation = useValidateAlert();
  const dismissMutation = useDismissAlert();
  const analyzeMutation = useAnalyzeAlert();
  const actionMutation = useAlertAction();

  const handleAction = (action: string) => {
    if (!alert) return;
    actionMutation.mutate(
      { id: alert.id, data: { operator_id: "web-operator", action } }
    );
  };

  if (isLoading) {
    return (
      <div className="animate-pulse space-y-4">
        <div className="h-8 w-48 bg-muted rounded" />
        <div className="h-64 bg-muted rounded-lg" />
        <div className="h-40 bg-muted rounded" />
      </div>
    );
  }

  if (!alert) {
    return (
      <div className="flex flex-col items-center justify-center h-64 text-muted-foreground">
        <ShieldAlert size={48} className="mb-4 opacity-20" />
        <p>Alert not found</p>
        <Link href="/alerts" className="text-sm text-indigo-400 hover:underline mt-2">
          Back to alerts
        </Link>
      </div>
    );
  }

  return (
    <div className="max-w-4xl space-y-6 pb-12">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Link href="/alerts" className="text-muted-foreground hover:text-foreground p-2 -ml-2 rounded-full hover:bg-muted transition-colors">
            <ArrowLeft size={20} />
          </Link>
          <div>
            <h2 className="text-xl font-bold tracking-tight">Case Response Hub</h2>
            <p className="text-xs text-muted-foreground font-mono">{alert.id} • {alert.camera_id}</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <StatusBadge status={alert.status} />
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: Image and Main Info */}
        <div className="lg:col-span-2 space-y-6">
          {/* Snapshot Image */}
          <div className="rounded-xl overflow-hidden border border-border bg-black aspect-video relative group">
            {alert.frame_base64 ? (
              <img
                src={`data:image/jpeg;base64,${alert.frame_base64}`}
                alt="Alert Snapshot"
                className="w-full h-full object-contain"
              />
            ) : (
              <div className="w-full h-full flex items-center justify-center text-muted-foreground bg-muted/20 italic">
                No snapshot available for this alert
              </div>
            )}
            <div className="absolute top-4 left-4">
              <SeverityBadge severity={alert.severity} />
            </div>
          </div>

          {/* Description & Recommendations */}
          <div className="rounded-xl border border-border bg-card p-6 shadow-sm space-y-6">
            <div>
              <h3 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground mb-2">Situation Overview</h3>
              <p className="text-lg text-foreground leading-relaxed">{alert.description}</p>
            </div>

            {alert.recommended_action && (
              <div className="bg-indigo-500/5 border border-indigo-500/20 rounded-lg p-4">
                <h3 className="text-sm font-semibold text-indigo-400 mb-1 flex items-center gap-2">
                  <ShieldAlert size={16} />
                  Recommended Protocol
                </h3>
                <p className="text-sm text-foreground/90 italic font-medium">{alert.recommended_action}</p>
              </div>
            )}

            <div className="grid grid-cols-2 gap-y-6 gap-x-4 pt-4 border-t border-border">
              <div>
                <p className="text-xs text-muted-foreground uppercase mb-1">Source Camera</p>
                <Link href={`/cameras/${alert.camera_id}`} className="font-semibold text-indigo-400 hover:underline">
                  {alert.camera_id}
                </Link>
              </div>
              <div>
                <p className="text-xs text-muted-foreground uppercase mb-1">Time Captured</p>
                <p className="font-mono text-sm">{formatTimestamp(alert.timestamp)}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground uppercase mb-1">Category</p>
                <p className="font-semibold capitalize">{alert.category.replace("_", " ")}</p>
              </div>
              {alert.dispatched_service && (
                <div>
                  <p className="text-xs text-muted-foreground uppercase mb-1">Response Action</p>
                  <p className="text-emerald-400 font-bold uppercase text-xs tracking-widest">{alert.dispatched_service.replace("_", " ")}</p>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Right Column: AI Analysis & Operator Controls */}
        <div className="space-y-6">
          {/* AI Analysis Card */}
          <div className="rounded-xl border border-border bg-card p-6 shadow-sm flex flex-col h-fit">
            <h3 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground mb-4 flex items-center gap-2">
              <BrainCircuit size={16} />
              AI Intelligence
            </h3>

            {alert.gemma_rationale ? (
              <div className="space-y-4">
                <div className="p-4 rounded-lg bg-background border border-border">
                  <p className="text-sm italic text-foreground/80 leading-relaxed">
                    {'“'}{alert.gemma_rationale}{'”'}
                  </p>
                  {alert.gemma_confidence && (
                    <div className="mt-3 flex items-center gap-2">
                      <div className="flex-1 h-1.5 bg-muted rounded-full overflow-hidden">
                        <div 
                          className="h-full bg-indigo-500 rounded-full" 
                          style={{ width: `${alert.gemma_confidence * 100}%` }}
                        />
                      </div>
                      <span className="text-[10px] font-bold text-indigo-400">
                        {(alert.gemma_confidence * 100).toFixed(0)}% CONF
                      </span>
                    </div>
                  )}
                </div>
                
                <button
                  onClick={() => analyzeMutation.mutate(alert.id)}
                  disabled={analyzeMutation.isPending}
                  className="w-full flex items-center justify-center gap-2 rounded-lg bg-indigo-500/10 border border-indigo-500/30 px-4 py-2 text-xs font-bold text-indigo-400 hover:bg-indigo-500/20 disabled:opacity-50 transition-all"
                >
                  <BrainCircuit size={14} />
                  {analyzeMutation.isPending ? "Re-analyzing Case..." : "Re-run AI Analysis"}
                </button>
              </div>
            ) : (
              <div className="flex flex-col items-center text-center py-6 space-y-4">
                <div className="p-3 bg-indigo-500/10 rounded-full text-indigo-400">
                  <BrainCircuit size={32} />
                </div>
                <div className="space-y-1">
                  <p className="text-sm font-medium">No Depth Analysis</p>
                  <p className="text-xs text-muted-foreground">Run Gemma Vision to get a multi-modal reasoning verification of this scene.</p>
                </div>
                <button
                  onClick={() => analyzeMutation.mutate(alert.id)}
                  disabled={analyzeMutation.isPending}
                  className="w-full flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-3 text-sm font-bold text-white hover:bg-indigo-700 disabled:opacity-50 shadow-lg shadow-indigo-600/20 transition-all"
                >
                  <BrainCircuit size={16} />
                  {analyzeMutation.isPending ? "Thinking with Gemma 3..." : "Verify with AI"}
                </button>
              </div>
            )}
          </div>

          {/* Tactical Action Center */}
          <div className="rounded-xl border border-border bg-card p-6 shadow-sm space-y-4">
            <h3 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground mb-2">Tactical Response</h3>
            
            <div className="grid grid-cols-1 gap-2">
              <button
                onClick={() => handleAction("dispatch_police")}
                disabled={actionMutation.isPending}
                className="w-full flex items-center justify-between gap-2 rounded-lg bg-red-600/10 border border-red-600/30 px-4 py-3 text-xs font-bold text-red-500 hover:bg-red-600/20 disabled:opacity-50 transition-all"
              >
                <div className="flex items-center gap-2">
                  <ShieldAlert size={16} />
                  <span>CALL POLICE</span>
                </div>
                <span className="text-[9px] bg-red-600/20 px-1 rounded text-red-400">DISPATCH</span>
              </button>

              <button
                onClick={() => handleAction("dispatch_ambulance")}
                disabled={actionMutation.isPending}
                className="w-full flex items-center justify-between gap-2 rounded-lg bg-orange-600/10 border border-orange-600/30 px-4 py-3 text-xs font-bold text-orange-500 hover:bg-orange-600/20 disabled:opacity-50 transition-all"
              >
                <div className="flex items-center gap-2">
                  <ShieldAlert size={16} />
                  <span>DISPATCH EMS</span>
                </div>
              </button>

            </div>

            <div className="pt-2 border-t border-border space-y-2">
              <button
                onClick={() => handleAction("resolve")}
                disabled={actionMutation.isPending}
                className="w-full flex items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-3 text-sm font-bold text-white hover:bg-emerald-700 shadow-md shadow-emerald-900/40"
              >
                <Check size={18} />
                Mark as Resolved
              </button>

              <button
                onClick={() => handleAction("mute")}
                disabled={actionMutation.isPending}
                className="w-full flex items-center justify-center gap-2 rounded-lg bg-muted border border-border px-4 py-2 text-xs font-bold text-foreground hover:bg-muted/80"
              >
                <X size={16} />
                Mute Alert
              </button>
            </div>
          </div>
        </div>

        {/* Technical Data Section */}
        <div className="rounded-xl border border-border bg-background p-6">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground mb-4">Telemetry Stream</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
             {alert.elevated_metrics && Object.entries(alert.elevated_metrics).map(([key, value]) => {
               const metric = value as ElevatedMetricValue;
               const displayValue = typeof metric.value === "number"
                 ? metric.value.toFixed(2)
                 : String(metric.value ?? "");
               return (
                 <div key={key} className="flex items-center justify-between p-3 rounded-lg bg-black/40 border border-white/5">
                    <span className="text-xs text-muted-foreground font-mono">{key}</span>
                    <span className={`text-xs font-bold font-mono ${metricColor(metric.level)}`}>
                      {displayValue}
                    </span>
                 </div>
               );
             })}
          </div>
        </div>
      </div>
    </div>
  );
}

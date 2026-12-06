import { cn, severityLabel } from "@/lib/utils";

interface SeverityBadgeProps {
  severity: string;
  className?: string;
}

export function SeverityBadge({ severity, className }: SeverityBadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide",
        severityLabel(severity),
        className
      )}
    >
      <span className={`severity-dot ${severity === "red" ? "severity-dot-red" : severity === "orange" ? "severity-dot-orange" : severity === "yellow" ? "severity-dot-yellow" : ""}`} />
      {severity}
    </span>
  );
}

interface StatusBadgeProps {
  status: string;
  className?: string;
}

const statusStyles: Record<string, string> = {
  pending_validation: "bg-yellow-500/20 text-yellow-400",
  validated: "bg-emerald-500/20 text-emerald-400",
  dismissed: "bg-slate-500/20 text-slate-400",
};

export function StatusBadge({ status, className }: StatusBadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider",
        statusStyles[status] || "bg-slate-500/20 text-slate-400",
        className
      )}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}

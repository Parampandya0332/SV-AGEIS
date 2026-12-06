import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatTimestamp(ts: string): string {
  return new Date(ts).toLocaleString();
}

export function formatRiskHour(hour?: number | null): string {
  return hour == null ? "—" : `${String(hour).padStart(2, "0")}:00`;
}

export function severityDot(severity: string): string {
  switch (severity) {
    case "red": return "severity-dot-red";
    case "orange": return "severity-dot-orange";
    case "yellow": return "severity-dot-yellow";
    default: return "severity-dot";
  }
}

export function severityLabel(severity: string): string {
  switch (severity) {
    case "red": return "bg-black text-white";
    case "orange": return "bg-neutral-800 text-white";
    case "yellow": return "bg-neutral-200 text-black";
    default: return "bg-neutral-100 text-neutral-600";
  }
}

export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws/dashboard";

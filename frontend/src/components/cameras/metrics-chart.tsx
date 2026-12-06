"use client";

import { useMetricsHistory } from "@/lib/queries";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";

interface MetricsChartProps {
  cameraId: string;
  hours?: number;
}

export function MetricsChart({ cameraId, hours = 1 }: Readonly<MetricsChartProps>) {
  const { data, isLoading } = useMetricsHistory(cameraId, hours);

  if (isLoading) {
    return (
      <div className="h-64 rounded-lg bg-muted animate-pulse" />
    );
  }

  if (!data?.snapshots?.length) {
    return (
      <div className="h-64 rounded-lg border border-border bg-card flex items-center justify-center text-muted-foreground text-sm">
        No metrics data available
      </div>
    );
  }

  // Transform data for recharts - reverse to get chronological order
  const chartData = [...data.snapshots].reverse().map((s) => ({
    time: new Date(s.timestamp).toLocaleTimeString(),
    person_count: s.person_count,
    brightness: s.avg_brightness,
    violence_detected: s.violence_detected ? 1 : 0,
    fall_detected: s.fall_detected ? 1 : 0,
  }));

  return (
    <div className="rounded-lg border border-border bg-card p-4">
      <h4 className="text-sm font-medium text-muted-foreground mb-3">
        Metrics History ({hours}h)
      </h4>
      <ResponsiveContainer width="100%" height={240}>
        <LineChart data={chartData}>
          <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
          <XAxis
            dataKey="time"
            tick={{ fontSize: 10, fill: "#94a3b8" }}
            interval="preserveStartEnd"
          />
          <YAxis tick={{ fontSize: 10, fill: "#94a3b8" }} />
          <Tooltip
            contentStyle={{
              backgroundColor: "#0f172a",
              border: "1px solid #334155",
              borderRadius: "8px",
              fontSize: "12px",
            }}
          />
          <Legend />
          <Line
            type="monotone"
            dataKey="person_count"
            stroke="#3b82f6"
            strokeWidth={2}
            dot={false}
            name="People"
          />
          <Line
            type="monotone"
            dataKey="brightness"
            stroke="#eab308"
            strokeWidth={2}
            dot={false}
            name="Brightness"
          />
          <Line
            type="monotone"
            dataKey="violence_detected"
            stroke="#ef4444"
            strokeWidth={2}
            dot={false}
            name="Violence"
          />
          <Line
            type="monotone"
            dataKey="fall_detected"
            stroke="#f97316"
            strokeWidth={2}
            dot={false}
            name="Fall"
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

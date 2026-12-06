"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useRiskTrends } from "@/lib/queries";
import { formatRiskHour } from "@/lib/utils";

const riskBands = [
  ["Low", "Up to 3"],
  ["Medium", "Above 3, up to 8"],
  ["High", "Above 8, up to 15"],
  ["Critical", "Above 15"],
];

export default function AnalyticsPage() {
  const { data, isLoading, isError } = useRiskTrends();
  const chartData = (data?.risk_scores ?? []).map(({ hour, score }) => ({
    hour: formatRiskHour(hour),
    score,
  }));
  const hasData = chartData.length > 0;
  const flaggedDetections = data?.risk_scores.reduce((sum, hour) => sum + hour.incident_count, 0);
  const summary = [
    {
      label: "Historical risk level",
      value: hasData ? data?.risk_level : "—",
      description: "Level assigned to the highest hourly score.",
    },
    {
      label: "Highest-scoring hour",
      value: formatRiskHour(data?.peak_risk_hour),
      description: "Recorded hour with the highest score. A dash means there was no positive score.",
    },
    {
      label: "Hours with data",
      value: data?.total_analyzed ?? "—",
      description: "Number of distinct hours of day with recorded measurements, out of 24.",
    },
    {
      label: "Flagged detections",
      value: flaggedDetections?.toLocaleString() ?? "—",
      description: "Violence, fall and harassment flags recorded across all cameras.",
    },
  ];

  return (
    <div className="space-y-5">
      <header className="overview-heading">
        <div>
          <h1>Camera Activity &amp; Risk</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Recorded camera measurements from the last 7 days, grouped by hour of day.
          </p>
        </div>
      </header>

      {isLoading ? (
        <p className="rounded-lg border border-border bg-card p-4 text-sm text-muted-foreground" role="status">
          Loading camera activity…
        </p>
      ) : isError && !data ? (
        <p className="rounded-lg border border-border bg-card p-4 text-sm text-muted-foreground" role="status">
          Camera activity could not be loaded.
        </p>
      ) : (
        <>
          <dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {summary.map(({ label, value, description }) => (
              <div key={label} className="rounded-xl border border-border bg-card p-4">
                <dt className="text-sm font-semibold">{label}</dt>
                <dd className="mt-2 text-2xl font-semibold capitalize tabular-nums">{value}</dd>
                <dd className="mt-2 text-xs leading-relaxed text-muted-foreground">{description}</dd>
              </div>
            ))}
          </dl>

          <section className="min-w-0 rounded-xl border border-border bg-card p-4 sm:p-5" aria-labelledby="risk-chart-title">
            <h2 id="risk-chart-title" className="text-lg font-semibold">Risk Score by Hour of Day</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              All cameras combined. The chart shows risk points and includes only hours with recorded data.
            </p>
            {hasData ? (
              <div className="mt-5 h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="4 4" />
                    <XAxis dataKey="hour" tick={{ fill: "var(--muted-foreground)", fontSize: 12 }} />
                    <YAxis tick={{ fill: "var(--muted-foreground)", fontSize: 12 }} width={52} allowDecimals />
                    <Tooltip
                      contentStyle={{ background: "var(--card)", borderColor: "var(--border)", borderRadius: 8 }}
                      labelStyle={{ color: "var(--foreground)" }}
                      itemStyle={{ color: "var(--accent)" }}
                      cursor={{ fill: "var(--muted)", fillOpacity: 0.5 }}
                    />
                    <Bar
                      dataKey="score"
                      name="Risk score (points)"
                      fill="var(--accent)"
                      radius={[4, 4, 0, 0]}
                      maxBarSize={48}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="mt-5 rounded-lg bg-muted p-4 text-sm text-muted-foreground">
                No camera measurements were recorded in this period.
              </p>
            )}
          </section>
        </>
      )}

      <section className="rounded-xl border border-border bg-card p-4 sm:p-5" aria-labelledby="risk-formula-title">
        <h2 id="risk-formula-title" className="text-lg font-semibold">How the Risk Score Is Calculated</h2>
        <p className="mt-1 text-sm text-muted-foreground">The formula is a weighted sum.</p>
        <p className="mt-3 rounded-lg bg-muted px-3 py-2 text-sm font-semibold">
          Hourly risk points = (0.1 × average people per measurement) + (2 × measurements flagged for violence)
        </p>
        <p className="mt-3 text-sm leading-relaxed text-muted-foreground">
          For example, an hourly average of 5 people and 4 violence flags gives 8.5 points, which is High.
          These are historical points. Repeated flags from the same event can be counted more than once.
          Fall and harassment flags appear in the detection count only.
        </p>
        <h3 className="mt-4 text-sm font-semibold">Risk levels by points</h3>
        <dl className="mt-2 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
          {riskBands.map(([level, range]) => (
            <div key={level} className="rounded-lg border border-border px-3 py-2">
              <dt className="font-semibold">{level}</dt>
              <dd className="text-xs text-muted-foreground">{range}</dd>
            </div>
          ))}
        </dl>
      </section>
    </div>
  );
}

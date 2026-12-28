"use client";

import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/surface";
import { plural } from "@/services/utils";
import type { Dashboard } from "@/types/api";

const short = new Intl.DateTimeFormat("en-GB", { month: "short", timeZone: "UTC" });
const long = new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });

export function UploadsChart({ data }: { data: Dashboard["monthly_uploads"] }) {
  const [table, setTable] = useState(false);
  const total = data.reduce((sum, d) => sum + d.uploads, 0);
  return (
    <Card>
      <CardHeader
        title="Files uploaded per month"
        description={`${plural(total, "file")} in the last 12 months, counting every version`}
        action={
          <Button size="sm" variant="ghost" onClick={() => setTable(!table)}>
            {table ? "Show chart" : "Show table"}
          </Button>
        }
      />
      {table ? (
        <table className="w-full text-sm">
          <thead className="border-b text-left text-ink-2">
            <tr>
              <th scope="col" className="px-5 py-2 font-medium">Month</th>
              <th scope="col" className="px-5 py-2 text-right font-medium">Files</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {data.map((d) => (
              <tr key={d.month}>
                <td className="px-5 py-1.5">{long.format(new Date(d.month))}</td>
                <td className="px-5 py-1.5 text-right tabular-nums">{d.uploads}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : total === 0 ? (
        <p className="px-5 py-16 text-center text-sm text-ink-2">Nothing uploaded in the last 12 months.</p>
      ) : (
        <div className="h-64 px-2 pt-5 pb-2" role="img" aria-label={`Bar chart: ${plural(total, "file")} uploaded over 12 months. Use Show table for the values.`}>
          <ResponsiveContainer>
            <BarChart data={data} margin={{ top: 8, right: 12, left: -18 }} accessibilityLayer={false}>
              <CartesianGrid vertical={false} stroke="var(--line)" />
              <XAxis
                dataKey="month"
                tickFormatter={(m: string) => short.format(new Date(m))}
                tick={{ fill: "var(--ink-2)", fontSize: 12 }}
                tickLine={false}
                axisLine={{ stroke: "var(--line)" }}
              />
              <YAxis allowDecimals={false} tick={{ fill: "var(--ink-2)", fontSize: 12 }} tickLine={false} axisLine={false} />
              <Tooltip
                cursor={{ fill: "var(--sunken)" }}
                content={({ active, payload }) => {
                  const point = payload?.[0]?.payload as Dashboard["monthly_uploads"][number] | undefined;
                  return active && point ? (
                    <div className="rounded-md border bg-surface px-3 py-2 text-sm shadow-lg">
                      <p className="font-semibold">{plural(point.uploads, "file")}</p>
                      <p className="text-ink-2">{long.format(new Date(point.month))}</p>
                    </div>
                  ) : null;
                }}
              />
              <Bar dataKey="uploads" fill="var(--chart)" maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}

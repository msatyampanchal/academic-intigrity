"use client";

import { useQuery } from "@tanstack/react-query";
import { QueryView } from "@/components/ui/query";
import { Badge, Card, CardHeader, PageHeader } from "@/components/ui/surface";
import { api } from "@/services/api";
import { formatNumber } from "@/services/utils";
import type { SystemStatus } from "@/types/api";

export default function AdminSystem() {
  const query = useQuery({
    queryKey: ["admin", "system"],
    queryFn: () => api<SystemStatus>("/admin/system"),
    refetchInterval: 30_000,
  });
  return (
    <>
      <PageHeader title="System" description="Checked live each time this page loads, and every 30 seconds." />
      <QueryView query={query}>
        {(s) => (
          <div className="grid items-start gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader title="Components" />
              <ul className="divide-y">
                {s.components.map((c) => (
                  <li key={c.name} className="flex items-center justify-between gap-4 px-5 py-3.5">
                    <div>
                      <p className="font-medium">{c.name}</p>
                      <p className="text-sm text-ink-2">{c.detail}</p>
                    </div>
                    {c.ok ? <Badge tone="success">Working</Badge> : <Badge tone="danger">Down</Badge>}
                  </li>
                ))}
              </ul>
            </Card>
            <Card>
              <CardHeader title="Totals" />
              <dl className="divide-y px-5">
                {(
                  [
                    ["Users", s.users],
                    ["Organisations", s.organisations],
                    ["Manuscripts", s.manuscripts],
                    ["Deleted files awaiting destruction", s.files_awaiting_destruction],
                  ] as const
                ).map(([label, n]) => (
                  <div key={label} className="flex justify-between gap-4 py-3">
                    <dt>{label}</dt>
                    <dd className="font-semibold tabular-nums">{formatNumber(n)}</dd>
                  </div>
                ))}
              </dl>
            </Card>
          </div>
        )}
      </QueryView>
    </>
  );
}

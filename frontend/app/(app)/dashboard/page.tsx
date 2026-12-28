"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { UploadsChart } from "@/components/app/uploads-chart";
import { Button } from "@/components/ui/button";
import { QueryView } from "@/components/ui/query";
import { Card, CardHeader, EmptyState, PageHeader } from "@/components/ui/surface";
import { useSession } from "@/hooks/use-session";
import { describeAction } from "@/services/activity";
import { api } from "@/services/api";
import { formatBytes, formatDate, formatDateTime, formatNumber, plural } from "@/services/utils";
import type { Dashboard } from "@/types/api";

const analysisNames: Record<Dashboard["analyses"][number]["type"], string> = {
  similarity: "Similarity",
  ai_detection: "AI-writing indicators",
  citations: "Citation verification",
  integrity: "Research integrity",
  writing_quality: "Writing quality",
  comparison: "Version comparison",
};

export default function DashboardPage() {
  const { membership, can } = useSession();
  const query = useQuery({
    queryKey: ["dashboard", membership?.organisation_id],
    queryFn: () => api<Dashboard>("/dashboard"),
  });
  const canCreate = can("manuscripts:create");
  return (
    <>
      <PageHeader
        title="Dashboard"
        description={query.data?.scope === "organisation" ? `Totals for ${membership?.name}` : undefined}
        action={
          canCreate && (
            <Button asChild>
              <Link href="/manuscripts/new">Add manuscript</Link>
            </Button>
          )
        }
      />
      <QueryView query={query} rows={6}>
        {(d) => (
          <div className="space-y-6">
            <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-line lg:grid-cols-4">
              <Figure label="Manuscripts" value={formatNumber(d.manuscripts)} />
              <Figure label="Versions" value={formatNumber(d.versions)} />
              <Figure label="Storage used" value={formatBytes(d.storage_bytes)} />
              <Figure label="Analysis credits" value={formatNumber(d.credits)} />
            </dl>

            <div className="grid items-start gap-6 lg:grid-cols-[1.6fr_1fr]">
              <UploadsChart data={d.monthly_uploads} />
              <Card>
                <CardHeader
                  title="Analyses"
                  description="No analysis engine has been released yet. Counts appear here once one is."
                />
                <dl className="divide-y px-5 text-sm">
                  {d.analyses.map((a) => (
                    <div key={a.type} className="flex justify-between gap-4 py-2.5">
                      <dt>{analysisNames[a.type]}</dt>
                      <dd className="text-ink-2 tabular-nums">
                        {a.completed} completed{a.pending > 0 && `, ${a.pending} pending`}
                      </dd>
                    </div>
                  ))}
                </dl>
              </Card>
            </div>

            <div className="grid items-start gap-6 lg:grid-cols-[1.6fr_1fr]">
              <Card>
                <CardHeader title="Recent manuscripts" />
                {d.recent_manuscripts.length === 0 ? (
                  <EmptyState
                    title={canCreate ? "Add your first manuscript" : "No manuscripts to show"}
                    action={
                      canCreate && (
                        <Button asChild variant="secondary">
                          <Link href="/manuscripts/new">Add manuscript</Link>
                        </Button>
                      )
                    }
                  >
                    {canCreate
                      ? "It is encrypted before it is stored, and nobody else can open it unless their role allows it."
                      : "Your role shows totals only, or nothing has been assigned to you yet."}
                  </EmptyState>
                ) : (
                  <ul className="divide-y">
                    {d.recent_manuscripts.map((m) => (
                      <li key={m.id}>
                        <Link href={`/manuscripts/${m.id}`} className="block px-5 py-3.5 hover:bg-sunken">
                          <span className="block font-medium break-words">{m.title}</span>
                          <span className="text-sm text-ink-2">
                            {plural(m.version_count, "version")}, updated {formatDate(m.updated_at)}
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
              <Card>
                <CardHeader title="Your recent activity" />
                {d.recent_activity.length === 0 ? (
                  <p className="px-5 py-6 text-sm text-ink-2">Uploads, downloads and deletions will be listed here.</p>
                ) : (
                  <ul className="divide-y px-5 text-sm">
                    {d.recent_activity.map((a) => (
                      <li key={a.id} className="py-2.5">
                        {describeAction(a.action)}
                        <span className="block text-[0.8125rem] text-ink-2">{formatDateTime(a.created_at)}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>
          </div>
        )}
      </QueryView>
    </>
  );
}

function Figure({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col bg-surface px-5 py-4">
      <dt className="text-sm text-ink-2">{label}</dt>
      <dd className="mt-1 text-2xl font-semibold">{value}</dd>
    </div>
  );
}

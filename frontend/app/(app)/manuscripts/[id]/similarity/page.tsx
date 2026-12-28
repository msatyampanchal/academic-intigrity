"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { SimilarityResult } from "@/components/app/similarity/result";
import { JobProgress, JobStopped, StartCheck } from "@/components/app/similarity/start";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { SelectField } from "@/components/ui/field";
import { QueryView } from "@/components/ui/query";
import { Card, CardHeader, PageHeader } from "@/components/ui/surface";
import { useSession } from "@/hooks/use-session";
import { api } from "@/services/api";
import { isRunning } from "@/services/similarity";
import { formatDateTime } from "@/services/utils";
import type { Job, ManuscriptDetail } from "@/types/api";

export default function SimilarityPage() {
  const { id } = useParams<{ id: string }>();
  const { membership } = useSession();
  const query = useQuery({
    queryKey: ["manuscript", membership?.organisation_id, id],
    queryFn: () => api<ManuscriptDetail>(`/manuscripts/${id}`),
  });
  return <QueryView query={query}>{(m) => <SimilarityView m={m} />}</QueryView>;
}

function SimilarityView({ m }: { m: ManuscriptDetail }) {
  const { membership, me, can } = useSession();
  const [versionId, setVersionId] = useState(m.latest_version.id);
  const [jobId, setJobId] = useState<string | null>(null);
  const [again, setAgain] = useState(false);
  const version = m.versions.find((v) => v.id === versionId) ?? m.latest_version;
  const canCompareOwn = m.owner.id === me?.id || can("manuscripts:read_all");
  const jobs = useQuery({
    queryKey: ["analyses", membership?.organisation_id, m.id],
    queryFn: () => api<Job[]>(`/manuscripts/${m.id}/analyses`),
    refetchInterval: (q) => (q.state.data?.some(isRunning) ? 1500 : false),
  });

  return (
    <>
      <PageHeader
        title="Similarity"
        description={
          <Link href={`/manuscripts/${m.id}`} className="break-words text-link underline underline-offset-2">
            {m.title}
          </Link>
        }
      />
      <QueryView query={jobs}>
        {(all) => {
          const mine = all.filter((j) => j.version_id === version.id && j.analysis_type === "similarity");
          const job = mine.find((j) => j.id === jobId) ?? mine[0];
          const start = (
            <StartCheck
              version={version}
              canCompareOwn={canCompareOwn}
              onStarted={() => {
                setJobId(null);
                setAgain(false);
              }}
            />
          );
          return (
            <div className="space-y-6">
              {(m.versions.length > 1 || mine.length > 0) && (
                <div className="flex flex-wrap items-end gap-3">
                  {m.versions.length > 1 && (
                    <SelectField
                      label="Version"
                      value={version.id}
                      onChange={(e) => {
                        setVersionId(e.target.value);
                        setJobId(null);
                      }}
                    >
                      {m.versions.map((v) => (
                        <option key={v.id} value={v.id}>
                          Version {v.version_number}
                          {v.id === m.latest_version.id && " (latest)"}
                        </option>
                      ))}
                    </SelectField>
                  )}
                  {mine.length > 1 && (
                    <SelectField label="Check" value={job!.id} onChange={(e) => setJobId(e.target.value)}>
                      {mine.map((j) => (
                        <option key={j.id} value={j.id}>
                          {formatDateTime(j.created_at)}
                          {j.compare_own && ", with own manuscripts"}
                          {j.status !== "completed" && ` (${isRunning(j) ? "in progress" : j.status})`}
                        </option>
                      ))}
                    </SelectField>
                  )}
                  {job && !mine.some(isRunning) && (
                    <Button variant="secondary" onClick={() => setAgain(true)}>
                      Check again
                    </Button>
                  )}
                </div>
              )}
              {!job ? (
                <Card>
                  <CardHeader title="Compare this text with published sources" />
                  <div className="p-5">{start}</div>
                </Card>
              ) : isRunning(job) ? (
                <JobProgress job={job} canControl={m.can_edit} />
              ) : job.status === "completed" ? (
                <SimilarityResult key={job.id} manuscriptId={m.id} job={job} />
              ) : (
                <JobStopped key={job.id} job={job} canControl={m.can_edit} />
              )}
              <Dialog open={again} onOpenChange={setAgain} title="Check again" description="Earlier results are kept.">
                {start}
              </Dialog>
            </div>
          );
        }}
      </QueryView>
    </>
  );
}

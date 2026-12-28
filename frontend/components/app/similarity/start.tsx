"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Alert, Card, CardHeader } from "@/components/ui/surface";
import { useFormAction } from "@/hooks/use-form-action";
import { useSession } from "@/hooks/use-session";
import { api } from "@/services/api";
import { jobErrors, jobSteps } from "@/services/similarity";
import { formatNumber, plural } from "@/services/utils";
import type { Job, Library, Version } from "@/types/api";

export function StartCheck({ version, canCompareOwn, onStarted }: {
  version: Version;
  canCompareOwn: boolean;
  onStarted?: () => void;
}) {
  const client = useQueryClient();
  const { membership } = useSession();
  const [own, setOwn] = useState(false);
  const key = useRef<string | null>(null); // kept until it succeeds, so a repeated click starts one check
  const library = useQuery({
    queryKey: ["library", membership?.organisation_id],
    queryFn: () => api<Library[]>("/analysis/similarity/library"),
  });
  const start = useFormAction(async () => {
    key.current ??= Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
    await api<Job>("/analysis/similarity", {
      json: { version_id: version.id, compare_own: own },
      headers: { "Idempotency-Key": key.current },
    });
    key.current = null;
    await client.invalidateQueries({ queryKey: ["analyses"] });
    onStarted?.();
  });
  const total = library.data?.reduce((n, l) => n + l.documents, 0);

  if (version.extraction_status === "failed") {
    return (
      <Alert tone="warning" title="This version cannot be checked">
        {jobErrors[version.extraction_error ?? ""] ?? jobErrors.unreadable}
      </Alert>
    );
  }
  return (
    <div className="space-y-4">
      <div className="max-w-prose space-y-2">
        <p>
          The check looks for wording that is identical or lightly edited in the source library, and lists possible paraphrases separately. It takes up to a minute for
          a typical article, and a few seconds more for each scanned page.
        </p>
        {library.data && (
          <p className="text-ink-2">
            {total ? (
              <>
                The library holds {library.data.map((l) => `${plural(l.documents, "article")} from ${l.provider}`).join(" and ")}.
                Websites, subscription journals and student papers are not searched.
              </>
            ) : (
              "The source library is empty, so a check cannot give a percentage unless you compare with your own manuscripts."
            )}
          </p>
        )}
      </div>
      {canCompareOwn && (
        <Check
          checked={own}
          onChange={setOwn}
          label="Also compare with my other manuscripts here"
          hint="Shows wording you have reused. An assigned reviewer is told that such matches exist, but not which manuscript they are in."
        />
      )}
      {start.error && <Alert tone="danger">{start.error.message}</Alert>}
      <Button pending={start.pending} onClick={() => start.run()}>
        Start similarity check
      </Button>
    </div>
  );
}

export function Check({ checked, onChange, label, hint, note }: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: React.ReactNode;
  hint?: string;
  note?: string;
}) {
  return (
    <label className="flex w-fit cursor-pointer items-start gap-2.5 text-sm">
      <input type="checkbox" className="mt-1 size-4 shrink-0 accent-[var(--primary)]" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span>
        {label}
        {note && <span className="text-ink-2"> {note}</span>}
        {hint && <span className="block max-w-prose text-[0.8125rem] text-ink-2">{hint}</span>}
      </span>
    </label>
  );
}

export function JobProgress({ job, canControl }: { job: Job; canControl: boolean }) {
  const client = useQueryClient();
  const cancel = useFormAction(async () => {
    await api<Job>(`/analysis/${job.id}/cancel`, { method: "POST" });
    await client.invalidateQueries({ queryKey: ["analyses"] });
  });
  const steps = ["uploaded", "extracting", "analysing_similarity"];
  const at = job.status === "validating" ? 1 : steps.indexOf(job.status);
  return (
    <Card>
      <CardHeader title="Check in progress" description="You can leave this page. You will be notified when it is done." />
      <div className="space-y-4 p-5">
        <ol className="space-y-2" role="status">
          {steps.map((s, i) => (
            <li key={s} aria-current={i === at ? "step" : undefined} className={i === at ? "font-medium" : "text-ink-2"}>
              <span className="mr-2 inline-block w-14 text-[0.8125rem] text-ink-2">{i < at ? "Done" : i === at ? "Now" : "Next"}</span>
              {jobSteps[s]}
            </li>
          ))}
        </ol>
        {cancel.error && cancel.error.code !== "analysis_finished" && <Alert tone="danger">{cancel.error.message}</Alert>}
        {canControl && (
          <Button variant="secondary" pending={cancel.pending} onClick={() => cancel.run()}>
            Cancel check
          </Button>
        )}
      </div>
    </Card>
  );
}

export function JobStopped({ job, canControl }: { job: Job; canControl: boolean }) {
  const client = useQueryClient();
  const retry = useFormAction(async () => {
    await api<Job>(`/analysis/${job.id}/retry`, { method: "POST" });
    await client.invalidateQueries({ queryKey: ["analyses"] });
  });
  const failed = job.status === "failed";
  const pointless = job.error_code === "no_text" || job.error_code === "unreadable";
  return (
    <Alert tone={failed ? "warning" : "neutral"} title={failed ? "The check did not finish" : "The check was cancelled"}>
      <p>{failed ? (jobErrors[job.error_code ?? ""] ?? jobErrors.internal_error) : "No result was produced."}</p>
      {retry.error && <p className="mt-2 text-red">{retry.error.message}</p>}
      {canControl && !pointless && (
        <Button size="sm" variant="secondary" className="mt-3" pending={retry.pending} onClick={() => retry.run()}>
          Run it again
        </Button>
      )}
    </Alert>
  );
}

export const words = (n: number) => `${formatNumber(n)} ${n === 1 ? "word" : "words"}`;

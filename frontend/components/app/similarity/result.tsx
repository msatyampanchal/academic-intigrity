"use client";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { SelectField } from "@/components/ui/field";
import { QueryView } from "@/components/ui/query";
import { Alert, Card, CardHeader } from "@/components/ui/surface";
import { useFormAction } from "@/hooks/use-form-action";
import { useSession } from "@/hooks/use-session";
import { api } from "@/services/api";
import { allPassages, defaultExclusions, exclusionQuery, kindMarks, kindNames, sectionName } from "@/services/similarity";
import { formatDate, formatDateTime, formatNumber, plural } from "@/services/utils";
import type { DocumentText, Exclusions, Job, Report, Similarity } from "@/types/api";
import { DocumentView } from "./document";
import { PassagePanel, SourceFacts } from "./passage";
import { Check, words } from "./start";

export function SimilarityResult({ manuscriptId, job }: { manuscriptId: string; job: Job }) {
  const { membership } = useSession();
  const [ex, setEx] = useState(defaultExclusions);
  const result = useQuery({
    queryKey: ["similarity", membership?.organisation_id, job.id, ex],
    queryFn: () => api<Similarity>(`/analysis/${job.id}/similarity?${exclusionQuery(ex)}`),
    placeholderData: keepPreviousData,
  });
  const text = useQuery({
    queryKey: ["text", membership?.organisation_id, job.version_id],
    queryFn: () => api<DocumentText>(`/manuscripts/${manuscriptId}/versions/${job.version_id}/text`),
    staleTime: Infinity,
  });
  return (
    <QueryView query={result} rows={8}>
      {(r) => (
        <div className="space-y-6" aria-busy={result.isPlaceholderData}>
          {result.isError && <Alert tone="danger">{result.error.message}</Alert>}
          <Summary r={r} ex={ex} setEx={setEx} />
          {r.outcome === "conclusive" && (
            <Findings key={job.id} r={r}>
              {text}
            </Findings>
          )}
          {r.outcome === "conclusive" && r.sources.length > 0 && <Sources r={r} ex={ex} setEx={setEx} />}
          <div className="grid items-start gap-6 lg:grid-cols-2">
            {r.outcome === "conclusive" && <Sections r={r} />}
            <Coverage r={r} />
          </div>
        </div>
      )}
    </QueryView>
  );
}

type Edit = { r: Similarity; ex: Exclusions; setEx: (ex: Exclusions) => void };

function Summary({ r, ex, setEx }: Edit) {
  const [reporting, setReporting] = useState(false);
  const set = (change: Partial<Exclusions>) => setEx({ ...ex, ...change });
  if (r.percent === null) {
    return (
      <Alert tone="neutral" title="No percentage for this check">
        {r.limitations.find((l) => l.code === "no_sources" || l.code === "too_short")?.text}
      </Alert>
    );
  }
  const included = r.matches.filter((m) => m.included).length;
  const scan = r.limitations.find((l) => l.code === "text_recognition");
  const poor = r.limitations.find((l) => l.code === "poor_scan");
  const changed = r.percent_before_exclusions !== r.percent;
  return (
    <Card className="grid lg:grid-cols-[1.1fr_1fr]">
      <div className="p-5">
        <h2 className="text-sm text-ink-2">Shared wording</h2>
        <p className="mt-1 text-5xl font-semibold tracking-tight" data-testid="percent">
          {r.percent}%
        </p>
        <p className="mt-3 max-w-prose">
          {words(r.matched_words)} of the {formatNumber(r.words_in_scope)} compared also appear, in the same order, in at least
          one source: {plural(included, "match", "matches")} from {plural(r.sources.filter((s) => s.matches > 0).length, "source")}.
        </p>
        {changed && <p className="mt-1 text-ink-2">With nothing left out, the figure is {r.percent_before_exclusions}%.</p>}
        {r.paraphrases.some((p) => p.included) && (
          <p className="mt-1 max-w-prose">
            {plural(r.paraphrases.filter((p) => p.included).length, "more passage")} may restate a source in other words. Not counted
            in the figure.
          </p>
        )}
        {scan && (
          <div className="mt-3">
            <Alert tone="warning" title={poor ? "This scan was hard to read" : "Read from a scan"}>
              {(poor ?? scan).text}
            </Alert>
          </div>
        )}
        <p className="mt-3 max-w-prose text-ink-2">
          This is not a finding of plagiarism. Shared wording can be quotation, standard phrasing, the author’s earlier work or
          coincidence. Read each passage in context.
        </p>
        {r.hidden_matches > 0 && (
          <p className="mt-3 max-w-prose text-ink-2">
            {plural(r.hidden_matches, "match", "matches")} with manuscripts you cannot open {r.hidden_matches === 1 ? "is" : "are"} not
            shown or counted here.
          </p>
        )}
        <Button className="mt-5" onClick={() => setReporting(true)}>
          Create PDF report
        </Button>
      </div>
      <fieldset className="border-t p-5 lg:border-t-0 lg:border-l">
        <legend className="float-left mb-3 w-full font-semibold">Leave out</legend>
        <div className="clear-both space-y-2.5">
          <Check checked={ex.references} onChange={(references) => set({ references })} label="Reference list" />
          <Check checked={ex.front_matter} onChange={(front_matter) => set({ front_matter })} label="Title, authors and affiliations" note="(before the first heading)" />
          <Check checked={ex.quoted} onChange={(quoted) => set({ quoted })} label="Text in quotation marks" />
          <Check checked={ex.cited} onChange={(cited) => set({ cited })} label="Text with a citation nearby" />
          <Check checked={ex.common} onChange={(common) => set({ common })} label="Common phrases" note="(short, and found in five or more sources)" />
          <div className="max-w-72 pt-1">
            <SelectField label="Short matches" value={ex.min_words} onChange={(e) => set({ min_words: Number(e.target.value) })}>
              <option value={0}>Keep all (8 words or more)</option>
              {[10, 15, 25, 50].map((n) => (
                <option key={n} value={n}>
                  Leave out under {n} words
                </option>
              ))}
            </SelectField>
          </div>
          <p className="max-w-prose pt-1 text-[0.8125rem] text-ink-2">
            The stored result does not change. A report states what was left out.
          </p>
        </div>
      </fieldset>
      <ReportDialog open={reporting} onOpenChange={setReporting} r={r} ex={ex} />
    </Card>
  );
}

function ReportDialog({ open, onOpenChange, r, ex }: { open: boolean; onOpenChange: (open: boolean) => void; r: Similarity; ex: Exclusions }) {
  const client = useQueryClient();
  const [author, setAuthor] = useState(true);
  const [report, setReport] = useState<Report | null>(null);
  const create = useFormAction(async () => {
    const made = await api<Report>("/reports", { json: { job_id: r.job.id, exclusions: ex, include_author: author } });
    setReport(made);
    void client.invalidateQueries({ queryKey: ["reports"] });
    void client.invalidateQueries({ queryKey: ["dashboard"] });
  });
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        onOpenChange(next);
        if (!next) {
          setReport(null);
          create.reset();
        }
      }}
      title={report ? "Report created" : "Create PDF report"}
      description={
        report
          ? "It is also listed under Reports."
          : `It records the current figure (${r.percent}%), what was left out, every counted passage beside its source, and the limits of the check.`
      }
    >
      {report ? (
        <div className="space-y-4">
          <p>
            Verification code <strong className="font-mono">{report.verification_code}</strong>
          </p>
          <DownloadReport id={report.id} variant="primary" />
        </div>
      ) : (
        <div className="space-y-5">
          <Check checked={author} onChange={setAuthor} label="Show the author’s name" hint="Turn this off for blind review. The title is always shown." />
          {create.error && <Alert tone="danger">{create.error.message}</Alert>}
          <Button pending={create.pending} onClick={() => create.run()}>
            Create report
          </Button>
        </div>
      )}
    </Dialog>
  );
}

export function DownloadReport({ id, variant = "secondary", size = "md", label }: {
  id: string;
  variant?: "primary" | "secondary";
  size?: "md" | "sm";
  label?: string;
}) {
  const download = useFormAction(async () => {
    const link = await api<{ url: string }>(`/reports/${id}/export`, { method: "POST" });
    window.location.assign(link.url);
  });
  return (
    <>
      <Button variant={variant} size={size} pending={download.pending} onClick={() => download.run()} aria-label={label}>
        Download PDF
      </Button>
      {download.error && <p role="alert" className="mt-2 text-sm text-red">{download.error.message}</p>}
    </>
  );
}

function Findings({ r, children: text }: { r: Similarity; children: ReturnType<typeof useQuery<DocumentText>> }) {
  const [reworded, setReworded] = useState(true);
  const possible = r.paraphrases.filter((p) => p.included).length;
  const passages = useMemo(() => allPassages(r.matches, reworded ? r.paraphrases : []), [r, reworded]);
  // Kept as a position in the text, so changing what is left out does not lose the reader's place.
  const [place, setPlace] = useState(0);
  const found = passages.findIndex((p) => p.end > place);
  const selected = found < 0 ? passages.length - 1 : found;
  const select = (i: number) => setPlace(passages[i]!.start);
  const toggle = possible > 0 && (
    <Check checked={reworded} onChange={setReworded} label={`Show possible paraphrases (${possible})`} />
  );
  if (passages.length === 0) {
    return (
      <Card>
        <CardHeader
          title="No shared passages"
          action={toggle}
          description={r.matches.length > 0 ? "Every match is left out by your settings." : "Nothing in the sources compared shares eight or more words in a row with this text."}
        />
      </Card>
    );
  }
  return (
    <Card>
      <CardHeader
        title="Passages in the text"
        description={
          <>
            {(["exact", "edited", "reworded"] as const)
              .filter((k) => k !== "reworded" || possible > 0)
              .map((k) => (
                <span key={k} className={`mr-2 inline-block rounded-sm px-1 text-ink underline underline-offset-4 ${kindMarks[k]}`}>
                  {kindNames[k]}
                </span>
              ))}
            <span className="block">Choose a number to see the source.</span>
          </>
        }
        action={toggle}
      />
      <QueryView query={text} rows={8}>
        {(doc) => (
          <div className="grid lg:grid-cols-[1.25fr_1fr]">
            <DocumentView doc={doc} passages={passages} selected={selected} onSelect={select} />
            <div className="border-t lg:max-h-[75dvh] lg:overflow-y-auto lg:border-t-0 lg:border-l">
              <PassagePanel key={passages[selected]!.start} doc={doc} passages={passages} selected={selected} onSelect={select} sources={r.sources} />
            </div>
          </div>
        )}
      </QueryView>
    </Card>
  );
}

function Sources({ r, ex, setEx }: Edit) {
  const [all, setAll] = useState(false);
  const listed = r.sources.filter((s) => s.matches > 0 || s.paraphrases > 0 || s.excluded);
  const shown = all ? listed : listed.slice(0, 8);
  if (listed.length === 0) return null;
  return (
    <Card>
      <CardHeader
        title="Sources"
        description="One passage can match several sources, so these shares can add up to more than the total. Untick a source to leave it out, for example your own published work."
      />
      <ul className="divide-y">
        {shown.map((s) => (
          <li key={s.id} className="flex flex-wrap items-start gap-x-4 gap-y-2 px-5 py-3.5">
            <input
              type="checkbox"
              aria-label={`Count ${s.title}`}
              className="mt-1 size-4 shrink-0 accent-[var(--primary)]"
              checked={!ex.sources.includes(s.id)}
              onChange={(e) => setEx({ ...ex, sources: e.target.checked ? ex.sources.filter((id) => id !== s.id) : [...ex.sources, s.id] })}
            />
            <div className="min-w-0 flex-1 basis-60">
              <SourceFacts source={s} />
              {s.manuscript_id && (
                <Link href={`/manuscripts/${s.manuscript_id}`} className="text-[0.8125rem] text-link underline underline-offset-2">
                  Open manuscript
                </Link>
              )}
            </div>
            <p className="text-right text-sm tabular-nums">
              {s.excluded ? (
                "Left out"
              ) : s.matches === 0 ? (
                <span className="text-ink-2">Possible paraphrase</span>
              ) : (
                <>
                  <span className="font-semibold">{s.percent}%</span>
                  <span className="block text-ink-2">{words(s.words)}</span>
                </>
              )}
            </p>
          </li>
        ))}
      </ul>
      {listed.length > shown.length && (
        <div className="border-t px-5 py-3">
          <Button size="sm" variant="ghost" onClick={() => setAll(true)}>
            Show all {listed.length} sources
          </Button>
        </div>
      )}
    </Card>
  );
}

function Sections({ r }: { r: Similarity }) {
  return (
    <Card>
      <CardHeader title="By section" description="Share of each section’s words that match a source." />
      <table className="w-full text-sm">
        <thead className="sr-only">
          <tr>
            <th scope="col">Section</th>
            <th scope="col">Share</th>
          </tr>
        </thead>
        <tbody className="divide-y">
          {r.sections.map((s) => (
            <tr key={s.kind}>
              <th scope="row" className="w-1/2 px-5 py-2.5 text-left font-normal">
                {sectionName(s.kind)}
                <span className="block text-[0.8125rem] text-ink-2">
                  {formatNumber(s.matched_words)} of {words(s.words)}
                </span>
              </th>
              <td className="py-2.5 pr-5">
                <span className="flex items-center gap-3">
                  <span aria-hidden className="h-2 flex-1 overflow-hidden rounded-r bg-sunken">
                    <span className="block h-full rounded-r bg-[var(--chart)]" style={{ width: `${s.percent}%` }} />
                  </span>
                  <span className="w-12 text-right tabular-nums">{s.percent}%</span>
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

function Coverage({ r }: { r: Similarity }) {
  const c = r.coverage;
  return (
    <Card>
      <CardHeader title="What was searched, and what this cannot show" />
      <div className="space-y-4 p-5 text-sm">
        <ul className="space-y-1.5">
          {c.library.length === 0 && <li>The source library was empty.</li>}
          {c.library.map((l) => (
            <li key={l.provider}>
              {l.provider}: {plural(l.documents, "article")}, updated {formatDate(l.updated_at)}. {formatNumber(c.library_compared)}{" "}
              shared some wording and were compared in full.
            </li>
          ))}
          <li>
            {c.own_requested
              ? `The author’s other manuscripts: ${c.own_compared} compared.`
              : "The author’s other manuscripts were not compared."}
          </li>
          <li>
            {c.paraphrase
              ? `Reworded passages were looked for in ${plural(c.paraphrase.documents, "article")} (model ${c.paraphrase.model}, run on our own servers).`
              : "Reworded passages were not looked for."}
          </li>
          <li>No websites, subscription databases or student papers were searched.</li>
        </ul>
        <ul className="list-disc space-y-1.5 pl-4 text-ink-2">
          {r.limitations.map((l) => (
            <li key={l.code}>{l.text}</li>
          ))}
        </ul>
        <p className="text-[0.8125rem] text-ink-2">
          Engine {r.engine} {r.engine_version}, finished {r.job.finished_at && formatDateTime(r.job.finished_at)}. The percentage is
          the number of distinct words in a match, divided by the words compared.
        </p>
      </div>
    </Card>
  );
}

"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { SelectField } from "@/components/ui/field";
import { Badge } from "@/components/ui/surface";
import { kindNames, type Passage, positionConverter, sectionName, segments } from "@/services/similarity";
import { formatDate } from "@/services/utils";
import type { DocumentText, SimilaritySource } from "@/types/api";
import { words } from "./start";

export function PassagePanel({ doc, passages, selected, onSelect, sources }: {
  doc: DocumentText;
  passages: Passage[];
  selected: number;
  onSelect: (index: number) => void;
  sources: SimilaritySource[];
}) {
  const passage = passages[selected]!;
  const [chosen, setChosen] = useState(0);
  const match = passage.matches[chosen] ?? passage.matches[0]!;
  const byId = new Map(sources.map((s) => [s.id, s]));
  const source = byId.get(match.source_id)!;
  const at = positionConverter(doc.text);
  return (
    <div className="space-y-4 p-5">
      <div className="flex items-center justify-between gap-3">
        <h3 className="font-semibold" aria-live="polite">
          Passage {selected + 1} of {passages.length}
        </h3>
        <div className="flex gap-1">
          <Button size="icon" variant="secondary" aria-label="Previous passage" disabled={selected === 0} onClick={() => onSelect(selected - 1)}>
            <ChevronLeft aria-hidden />
          </Button>
          <Button size="icon" variant="secondary" aria-label="Next passage" disabled={selected === passages.length - 1} onClick={() => onSelect(selected + 1)}>
            <ChevronRight aria-hidden />
          </Button>
        </div>
      </div>
      <div className="flex flex-wrap gap-1.5">
        <Badge tone={match.kind === "exact" ? "info" : match.kind === "edited" ? "success" : "neutral"}>
          {kindNames[match.kind]}
          {match.kind === "edited" && `, ${Math.round(match.strength * 100)}% identical`}
        </Badge>
        <Badge>{words(match.words)}</Badge>
        <Badge>{sectionName(match.section)}</Badge>
        {match.page && <Badge>Page {match.page}</Badge>}
        <Badge>{match.cited ? "Citation nearby" : "No citation nearby"}</Badge>
        {match.quoted && <Badge>In quotation marks</Badge>}
        {match.common && <Badge>Common phrase</Badge>}
      </div>
      {match.kind === "reworded" && (
        <p className="text-sm text-ink-2">
          A language model judged these close in meaning ({match.strength.toFixed(2)} out of 1). It can be wrong, and restating a
          cited source is normal. Not part of the percentage.
        </p>
      )}
      {passage.matches.length > 1 && (
        <SelectField
          label={`Found in ${passage.matches.length} places`}
          value={passage.matches.indexOf(match)}
          onChange={(e) => setChosen(Number(e.target.value))}
        >
          {passage.matches.map((m, i) => (
            <option key={m.id} value={i}>
              {byId.get(m.source_id)?.title} ({words(m.words)})
            </option>
          ))}
        </SelectField>
      )}
      <Excerpt
        label="Manuscript"
        text={doc.text.slice(at(match.char_start), at(match.char_end))}
        identical={match.identical.map(([a, b]) => [at(a) - at(match.char_start), at(b) - at(match.char_start)])}
      />
      <SourceExcerpt match={match} />
      <SourceFacts source={source} />
    </div>
  );
}

function SourceExcerpt({ match }: { match: Passage["matches"][number] }) {
  const at = positionConverter(match.source.text);
  return (
    <Excerpt
      label="Source"
      before={match.source.before}
      text={match.source.text}
      after={match.source.after}
      identical={match.source.identical.map(([a, b]) => [at(a), at(b)])}
    />
  );
}

const CONTEXT = 160; // the server sends at most this much on either side

/** Drops a word cut in half, and marks the cut. Shorter context means the source itself starts or ends there. */
function wholeWords(text: string, cut: "start" | "end"): string {
  if (text.length < CONTEXT) return text;
  return cut === "start" ? `…${text.replace(/^\S*\s/, "")}` : `${text.replace(/\s\S*$/, "")}…`;
}

function Excerpt({ label, before, text, after, identical }: {
  label: string;
  before?: string;
  text: string;
  after?: string;
  identical: [number, number][];
}) {
  return (
    <div>
      <h4 className="text-[0.8125rem] font-medium text-ink-2">{label}</h4>
      <p className="mt-1 max-h-72 overflow-y-auto rounded-md border bg-page px-3 py-2 font-serif leading-relaxed break-words" tabIndex={0} role="region" aria-label={`${label} passage`}>
        {before && <span className="text-ink-2">{wholeWords(before, "start")}</span>}
        {segments(text, 0, text.length, identical).map((s) =>
          s.marked ? (
            <mark key={s.from} className="rounded-sm bg-blue-wash text-ink underline decoration-link decoration-1 underline-offset-4">
              {s.text}
            </mark>
          ) : (
            <span key={s.from}>{s.text}</span>
          ),
        )}
        {after && <span className="text-ink-2">{wholeWords(after, "end")}</span>}
      </p>
    </div>
  );
}

export function SourceFacts({ source: s }: { source: SimilaritySource }) {
  const authors = s.authors.slice(0, 3).join(", ") + (s.authors.length > 3 ? " et al." : "");
  return (
    <div className="text-sm">
      <p className="font-medium break-words">
        {s.title} {s.is_retracted && <Badge tone="warning">Retracted</Badge>}
      </p>
      <p className="text-ink-2">
        {s.kind === "own" ? (
          "Another manuscript by the same author, in this workspace"
        ) : (
          <>{[authors, s.published_on && formatDate(s.published_on)].filter(Boolean).join(", ")}</>
        )}
      </p>
      {s.kind === "library" && (
        <p className="text-[0.8125rem] break-words text-ink-2">
          {s.url?.startsWith("https://") && (
            <a href={s.url} target="_blank" rel="noreferrer" className="text-link underline underline-offset-2">
              Open source
            </a>
          )}
          {s.doi && `, doi:${s.doi}`}. {s.provider && s.provider}, {s.licence}
          {s.retrieved_at && `, retrieved ${formatDate(s.retrieved_at)}`}
        </p>
      )}
    </div>
  );
}

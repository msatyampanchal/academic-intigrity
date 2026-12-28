import type { Exclusions, Job, Paraphrase, SimilarityMatch } from "@/types/api";

export const defaultExclusions: Exclusions = {
  references: true,
  front_matter: false,
  quoted: false,
  cited: false,
  common: false,
  min_words: 0,
  sources: [],
};

export function exclusionQuery(ex: Exclusions): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(ex)) {
    if (Array.isArray(value)) value.forEach((v) => query.append(key, v));
    else query.set(key, String(value));
  }
  return query.toString();
}

const sectionNames: Record<string, string> = {
  front_matter: "Title and front matter",
  data_availability: "Data availability",
  conflicts: "Conflicts of interest",
  literature: "Literature review",
  other: "Unlabelled text",
};
export const sectionName = (kind: string) =>
  sectionNames[kind] ?? kind.charAt(0).toUpperCase() + kind.slice(1).replaceAll("_", " ");

export const isRunning = (job: Job) => !["completed", "failed", "cancelled"].includes(job.status);

export const jobSteps: Record<string, string> = {
  uploaded: "Waiting to start",
  validating: "Checking the file",
  extracting: "Reading the text",
  analysing_similarity: "Comparing with sources",
};

export const jobErrors: Record<string, string> = {
  no_text: "No text could be read from this file. If it is a scan, it may be too faint, handwritten or in another script. Try a clearer scan, or paste the text.",
  unreadable: "Text could not be read from this file. It may be damaged. Try saving it again, or paste the text.",
  timed_out: "This took too long and was stopped. Try again, or upload the text in a simpler format.",
  worker_lost: "The service stopped before this finished. Try again.",
  internal_error: "Something went wrong on our side. No result was produced. Try again.",
};

/** The server counts characters; JavaScript counts UTF-16 units, so symbols such as 𝑥 take two. */
export function positionConverter(text: string): (position: number) => number {
  if (!/[\ud800-\udbff]/.test(text)) return (p) => p;
  const offsets: number[] = [];
  let at = 0;
  for (const char of text) {
    offsets.push(at);
    at += char.length;
  }
  offsets.push(at);
  return (p) => offsets[p] ?? at;
}

export type Kind = "exact" | "edited" | "reworded";
export type Evidence = Omit<SimilarityMatch, "classification"> & { kind: Kind };
export type Passage = { start: number; end: number; kind: Kind; matches: Evidence[] };

export const kindNames: Record<Kind, string> = {
  exact: "Word for word",
  edited: "Lightly edited",
  reworded: "Possible paraphrase",
};

/** Colour is backed by the line style, so the three kinds differ without colour too. */
export const kindMarks: Record<Kind, string> = {
  exact: "bg-blue-wash decoration-link",
  edited: "bg-teal-wash decoration-teal decoration-dashed",
  reworded: "bg-sunken decoration-ink-2 decoration-dotted",
};

const fromMatch = (m: SimilarityMatch): Evidence => ({ ...m, kind: m.classification === "exact" ? "exact" : "edited" });
const fromParaphrase = (p: Paraphrase): Evidence => ({
  ...p,
  kind: "reworded",
  strength: p.similarity,
  identical: [],
  common: false,
});

/** Passages in reading order. Paraphrases stay apart from shared wording, because they mean something different. */
export function allPassages(matches: SimilarityMatch[], paraphrases: Paraphrase[]): Passage[] {
  return [...toPassages(matches.map(fromMatch)), ...toPassages(paraphrases.map(fromParaphrase))].sort(
    (a, b) => a.start - b.start,
  );
}

/** Matches that overlap in the manuscript are one passage with several sources. */
function toPassages(matches: Evidence[]): Passage[] {
  const passages: Passage[] = [];
  for (const m of matches.filter((x) => x.included).sort((a, b) => a.char_start - b.char_start)) {
    const last = passages.at(-1);
    if (last && m.char_start < last.end) {
      last.end = Math.max(last.end, m.char_end);
      last.matches.push(m);
    } else {
      passages.push({ start: m.char_start, end: m.char_end, kind: m.kind, matches: [m] });
    }
  }
  for (const p of passages) {
    p.matches.sort((a, b) => b.words - a.words);
    p.kind = p.matches[0]!.kind;
  }
  return passages;
}

/** Cut `text` from `start` to `end` wherever a range begins or ends. */
export function segments(text: string, start: number, end: number, ranges: [number, number][]) {
  const cuts = new Set([start, end]);
  for (const [a, b] of ranges) {
    if (a > start && a < end) cuts.add(a);
    if (b > start && b < end) cuts.add(b);
  }
  const points = [...cuts].sort((a, b) => a - b);
  return points.slice(0, -1).map((from, i) => ({
    from,
    text: text.slice(from, points[i + 1]),
    marked: ranges.some(([a, b]) => a <= from && from < b),
  }));
}

import type { Exclusions, Job, SimilarityMatch } from "@/types/api";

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
  no_text: "This file has no readable text. It may be a scan. Upload a version with selectable text; scans cannot be read yet.",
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

export type Passage = { start: number; end: number; exact: boolean; matches: SimilarityMatch[] };

/** Matches that overlap in the manuscript are one passage with several sources. */
export function toPassages(matches: SimilarityMatch[]): Passage[] {
  const passages: Passage[] = [];
  for (const m of matches.filter((x) => x.included).sort((a, b) => a.char_start - b.char_start)) {
    const last = passages.at(-1);
    if (last && m.char_start < last.end) {
      last.end = Math.max(last.end, m.char_end);
      last.matches.push(m);
    } else {
      passages.push({ start: m.char_start, end: m.char_end, exact: false, matches: [m] });
    }
  }
  for (const p of passages) {
    p.matches.sort((a, b) => b.words - a.words);
    p.exact = p.matches[0]!.classification === "exact";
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

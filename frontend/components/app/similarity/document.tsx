"use client";

import { useEffect, useMemo, useRef } from "react";
import { type Passage, positionConverter, segments } from "@/services/similarity";
import { cn } from "@/services/utils";
import type { DocumentText } from "@/types/api";

/** The manuscript's text. Each shared passage is shaded and numbered; the number is a button. */
export function DocumentView({ doc, passages, selected, onSelect }: {
  doc: DocumentText;
  passages: Passage[];
  selected: number;
  onSelect: (index: number) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const moved = useRef(false);
  const paragraphs = useMemo(() => {
    const at = positionConverter(doc.text);
    const headings = new Set(doc.sections.filter((s) => s.heading).map((s) => s.start));
    const pages = doc.page_starts.map((start, i) => ({ start, page: i + 1 }));
    let next = 0;
    return doc.paragraphs.map(([start, end]) => {
      let page: number | null = null;
      while (next < pages.length && pages[next]!.start <= start) page = pages[next++]!.page;
      return { start, end, page, heading: headings.has(start), at };
    });
  }, [doc]);

  // Scroll the document only, and only after a choice: the page itself never jumps.
  useEffect(() => {
    if (!moved.current) return void (moved.current = true);
    const mark = box.current?.querySelector<HTMLElement>(`[data-passage="${selected}"]`);
    if (mark && box.current) {
      const top = mark.getBoundingClientRect().top - box.current.getBoundingClientRect().top;
      box.current.scrollBy({ top: top - box.current.clientHeight / 3 });
    }
  }, [selected]);

  return (
    <div
      ref={box}
      tabIndex={0}
      role="region"
      aria-label="Manuscript text"
      className="max-h-[75dvh] overflow-y-auto px-5 py-4 font-serif text-[1.0625rem] leading-relaxed break-words"
    >
      {paragraphs.map((p) => {
        const inside = passages.flatMap((x, i) => (x.start < p.end && x.end > p.start ? [{ ...x, i }] : []));
        return (
          <div key={p.start}>
            {p.page !== null && (
              <p className="my-3 border-t pt-1 font-sans text-xs text-ink-2">Page {p.page}</p>
            )}
            <p className={cn("mb-3 whitespace-pre-wrap", p.heading && "mt-5 font-semibold")}>
              {inside.length === 0
                ? doc.text.slice(p.at(p.start), p.at(p.end))
                : segments(doc.text, p.at(p.start), p.at(p.end), inside.map((x) => [p.at(x.start), p.at(x.end)])).map((s) => {
                    const x = s.marked && inside.find((y) => p.at(y.start) <= s.from && s.from < p.at(y.end));
                    if (!x) return s.text;
                    return (
                      <mark
                        key={s.from}
                        data-passage={x.i}
                        onClick={() => onSelect(x.i)}
                        className={cn(
                          "cursor-pointer rounded-sm px-0.5 text-ink underline decoration-1 underline-offset-4",
                          x.exact ? "bg-blue-wash decoration-link" : "bg-teal-wash decoration-teal decoration-dashed",
                          x.i === selected && "outline-2 outline-link",
                        )}
                      >
                        {s.text}
                        {p.at(x.start) === s.from && (
                          <button
                            type="button"
                            aria-pressed={x.i === selected}
                            aria-label={`Passage ${x.i + 1}, ${x.exact ? "word for word" : "lightly edited"}`}
                            onClick={() => onSelect(x.i)}
                            className={cn("ml-1 rounded px-1 align-super font-sans text-[0.6875rem] leading-none font-semibold", x.exact ? "text-link" : "text-teal")}
                          >
                            {x.i + 1}
                          </button>
                        )}
                      </mark>
                    );
                  })}
            </p>
          </div>
        );
      })}
    </div>
  );
}

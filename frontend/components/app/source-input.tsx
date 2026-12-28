"use client";

import { FileText, Upload } from "lucide-react";
import { useId, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { TextArea } from "@/components/ui/field";
import { cn, formatBytes } from "@/services/utils";

const ACCEPT = ".pdf,.docx,.odt,.rtf,.txt,.tex";

export type Source = { file: File | null; text: string };
export const emptySource: Source = { file: null, text: "" };
export const hasSource = (s: Source) => s.file !== null || s.text.trim() !== "";

export function appendSource(form: FormData, source: Source) {
  if (source.file) form.set("file", source.file);
  else form.set("text", source.text);
}

/** Choose a file, drop one, or paste text. */
export function SourceInput({ value, onChange, error }: {
  value: Source;
  onChange: (source: Source) => void;
  error?: string;
}) {
  const [mode, setMode] = useState<"file" | "text">("file");
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const id = useId();

  const choose = (next: "file" | "text") => {
    setMode(next);
    onChange(emptySource);
  };

  return (
    <fieldset className="space-y-3">
      <legend className="mb-1.5 text-sm font-medium">Manuscript</legend>
      <div className="inline-flex rounded-md border border-control p-0.5 text-sm">
        {(["file", "text"] as const).map((m) => (
          <label
            key={m}
            className={cn(
              "cursor-pointer rounded px-3 py-1.5 has-focus-visible:outline-2 has-focus-visible:outline-link",
              mode === m ? "bg-primary font-medium text-white" : "hover:bg-sunken",
            )}
          >
            <input type="radio" name={`${id}-mode`} className="sr-only" checked={mode === m} onChange={() => choose(m)} />
            {m === "file" ? "Upload a file" : "Paste text"}
          </label>
        ))}
      </div>

      {mode === "text" ? (
        <TextArea
          label="Text"
          className="min-h-56 font-serif text-base"
          value={value.text}
          onChange={(e) => onChange({ file: null, text: e.target.value })}
          error={error}
        />
      ) : (
        <div>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setOver(true);
            }}
            onDragLeave={() => setOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setOver(false);
              const file = e.dataTransfer.files[0];
              if (file) onChange({ file, text: "" });
            }}
            className={cn(
              "flex flex-wrap items-center gap-4 rounded-md border border-dashed border-control p-5",
              over && "border-link bg-blue-wash",
            )}
          >
            {value.file ? <FileText className="size-6 text-link" aria-hidden /> : <Upload className="size-6 text-ink-2" aria-hidden />}
            <div className="min-w-0 flex-1">
              <p className="font-medium break-all">{value.file ? value.file.name : "Drop a file here"}</p>
              <p className="text-[0.8125rem] text-ink-2">
                {value.file ? formatBytes(value.file.size) : "PDF, DOCX, ODT, RTF, TXT or TEX, up to 25 MB"}
              </p>
            </div>
            <Button variant="secondary" onClick={() => input.current?.click()}>
              {value.file ? "Choose another" : "Choose file"}
            </Button>
            <input
              ref={input}
              type="file"
              accept={ACCEPT}
              aria-label="Manuscript file"
              className="sr-only"
              tabIndex={-1}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) onChange({ file, text: "" });
                e.target.value = "";
              }}
            />
          </div>
          {error && <p className="mt-1.5 text-[0.8125rem] text-red">{error}</p>}
        </div>
      )}
    </fieldset>
  );
}

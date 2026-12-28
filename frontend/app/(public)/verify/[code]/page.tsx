"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useId, useState } from "react";
import { QueryView } from "@/components/ui/query";
import { Alert } from "@/components/ui/surface";
import { api } from "@/services/api";
import { formatDateTime } from "@/services/utils";
import type { Verification } from "@/types/api";

export default function VerifyPage() {
  const code = decodeURIComponent(useParams<{ code: string }>().code).toUpperCase();
  const query = useQuery({
    queryKey: ["verify", code],
    queryFn: () => api<Verification>(`/verify/${encodeURIComponent(code)}`, { auth: false }),
  });
  return (
    <div className="mx-auto max-w-2xl px-6 py-14">
      <h1 className="font-serif text-4xl font-semibold">Verify a report</h1>
      <p className="mt-3 text-ink-2">
        Code <span className="font-mono break-all text-ink">{code}</span>
      </p>
      <div className="mt-8">
        <QueryView query={query}>
          {(v) =>
            v.valid ? (
              <div className="space-y-6">
                <Alert tone="success" title="A report with this code was issued here">
                  Issued {formatDateTime(v.issued_at!)}. This page does not show the manuscript, its author or the result.
                </Alert>
                <CompareFile expected={v.content_sha256!} />
              </div>
            ) : (
              <Alert tone="warning" title="No current report has this code">
                Check the code for typing mistakes. A report also stops being valid when its manuscript is deleted.
              </Alert>
            )
          }
        </QueryView>
      </div>
    </div>
  );
}

/** The file is hashed in this browser and never uploaded. */
function CompareFile({ expected }: { expected: string }) {
  const id = useId();
  const [same, setSame] = useState<boolean | null>(null);
  const compare = async (file: File | undefined) => {
    setSame(null);
    if (!file) return;
    const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
    setSame(Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("") === expected);
  };
  return (
    <section>
      <h2 className="font-serif text-xl font-semibold">Is your copy unaltered?</h2>
      <p className="mt-2 text-ink-2">
        A real code can be copied onto an altered file. Choose your PDF to compare it with the one issued. It is checked in your
        browser and is not uploaded.
      </p>
      <label htmlFor={id} className="mt-4 block text-sm font-medium">
        Report PDF
      </label>
      <input id={id} type="file" accept="application/pdf" className="mt-1.5 block w-full text-sm" onChange={(e) => void compare(e.target.files?.[0])} />
      <div className="mt-4" aria-live="polite">
        {same === true && <Alert tone="success" title="This file is exactly as issued" />}
        {same === false && (
          <Alert tone="warning" title="This file is not the one issued">
            It was changed, saved again by another program, or is a different report. Ask for the original.
          </Alert>
        )}
      </div>
      <details className="mt-4 text-[0.8125rem] text-ink-2">
        <summary className="w-fit cursor-pointer">Fingerprint of the issued file</summary>
        <p className="mt-1 font-mono break-all">SHA-256 {expected}</p>
      </details>
    </section>
  );
}

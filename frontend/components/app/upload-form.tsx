"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/surface";
import { useFormAction } from "@/hooks/use-form-action";
import { api } from "@/services/api";
import type { ManuscriptDetail } from "@/types/api";
import { appendSource, emptySource, hasSource, SourceInput } from "./source-input";

/** Shared by "new manuscript" and "new version": source, duplicate handling and submission. */
export function UploadForm({ path, submit, onDone, children, cancel }: {
  path: string;
  submit: string;
  onDone: (manuscript: ManuscriptDetail) => void;
  children: (fields: Record<string, string>) => React.ReactNode;
  cancel?: React.ReactNode;
}) {
  const client = useQueryClient();
  const [source, setSource] = useState(emptySource);
  const [missing, setMissing] = useState(false);
  const upload = useFormAction(async (form: FormData, allowDuplicate: boolean) => {
    appendSource(form, source);
    if (allowDuplicate) form.set("allow_duplicate", "true");
    const manuscript = await api<ManuscriptDetail>(path, { form });
    await client.invalidateQueries();
    onDone(manuscript);
  });
  const duplicate =
    upload.error?.code === "duplicate_document" ? (upload.error.details as { manuscript_id: string }) : null;

  const onSubmit = (event: React.SyntheticEvent<HTMLFormElement, SubmitEvent>) => {
    event.preventDefault();
    if (!hasSource(source)) return setMissing(true);
    const again = (event.nativeEvent.submitter as HTMLButtonElement | null)?.value === "allow";
    const data = new FormData(event.currentTarget);
    const form = new FormData();
    for (const name of ["title", "discipline", "note"]) if (data.has(name)) form.set(name, data.get(name)!);
    void upload.run(form, again);
  };

  return (
    <form noValidate onSubmit={onSubmit} className="space-y-6">
      {duplicate ? (
        <Alert tone="warning" title="You already have this file">
          <p>{upload.error?.message}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button asChild size="sm" variant="secondary">
              <Link href={`/manuscripts/${duplicate.manuscript_id}`}>Open that manuscript</Link>
            </Button>
            <Button type="submit" name="intent" value="allow" size="sm" variant="secondary" pending={upload.pending}>
              Add it anyway
            </Button>
          </div>
        </Alert>
      ) : (
        upload.error &&
        upload.error.code !== "validation_error" && (
          <Alert tone="danger" title="The manuscript was not added">
            {upload.error.message}
          </Alert>
        )
      )}
      {children(upload.fields)}
      <SourceInput
        value={source}
        onChange={(s) => {
          setSource(s);
          setMissing(false);
          upload.reset();
        }}
        error={missing ? "Choose a file or paste your text." : upload.fields.file}
      />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" pending={upload.pending}>
          {upload.pending ? "Encrypting and storing" : submit}
        </Button>
        {cancel}
      </div>
    </form>
  );
}

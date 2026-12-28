"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { UploadForm } from "@/components/app/upload-form";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { TextArea } from "@/components/ui/field";
import { QueryView } from "@/components/ui/query";
import { Alert, Badge, Card, CardHeader, PageHeader } from "@/components/ui/surface";
import { useFormAction } from "@/hooks/use-form-action";
import { useSession } from "@/hooks/use-session";
import { api } from "@/services/api";
import { jobErrors } from "@/services/similarity";
import { formatBytes, formatDate, formatDateTime, formatNumber, plural } from "@/services/utils";
import type { DownloadLink, ManuscriptDetail, Version } from "@/types/api";

export default function ManuscriptPage() {
  const { id } = useParams<{ id: string }>();
  const { membership } = useSession();
  const query = useQuery({
    queryKey: ["manuscript", membership?.organisation_id, id],
    queryFn: () => api<ManuscriptDetail>(`/manuscripts/${id}`),
  });
  return <QueryView query={query}>{(m) => <Detail m={m} />}</QueryView>;
}

function Detail({ m }: { m: ManuscriptDetail }) {
  const router = useRouter();
  const client = useQueryClient();
  const { me } = useSession();
  const [adding, setAdding] = useState(false);
  const [deleting, setDeleting] = useState(false);

  return (
    <>
      <PageHeader
        title={m.title}
        description={[m.discipline, `uploaded by ${m.owner.id === me?.id ? "you" : m.owner.full_name}`, formatDate(m.created_at)]
          .filter(Boolean)
          .join(", ")}
        action={
          <>
          {m.can_edit && (
            <>
              <Button variant="secondary" onClick={() => setDeleting(true)}>
                <Trash2 aria-hidden /> Delete
              </Button>
              <Button variant="secondary" onClick={() => setAdding(true)}>Add version</Button>
            </>
          )}
          <Button asChild>
            <Link href={`/manuscripts/${m.id}/similarity`}>Similarity</Link>
          </Button>
          </>
        }
      />
      {m.expires_at && (
        <Alert tone="warning" className="mb-6">
          This workspace’s retention period deletes this manuscript on {formatDate(m.expires_at)}. Adding a version restarts
          the period.
        </Alert>
      )}
      <Card>
        <CardHeader title="Versions" description="Each version is kept exactly as it was uploaded." />
        <ol className="divide-y">
          {m.versions.map((v) => (
            <VersionRow key={v.id} manuscriptId={m.id} v={v} latest={v.id === m.latest_version.id} />
          ))}
        </ol>
      </Card>

      <Dialog open={adding} onOpenChange={setAdding} title="Add version">
        <UploadForm path={`/manuscripts/${m.id}/versions`} submit="Add version" onDone={() => setAdding(false)}>
          {(fields) => (
            <TextArea
              label="What changed (optional)"
              name="note"
              maxLength={1000}
              className="min-h-20"
              error={fields.note}
            />
          )}
        </UploadForm>
      </Dialog>
      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title="Delete this manuscript?"
        description={`“${m.title}” and ${m.version_count === 1 ? "its file" : `all ${m.version_count} versions`} will be destroyed. This cannot be undone.`}
        confirm="Delete permanently"
        onConfirm={async () => {
          await api(`/manuscripts/${m.id}`, { method: "DELETE" });
          client.removeQueries({ queryKey: ["manuscript"] });
          void client.invalidateQueries();
          router.replace("/manuscripts");
        }}
      />
    </>
  );
}

function VersionRow({ manuscriptId, v, latest }: { manuscriptId: string; v: Version; latest: boolean }) {
  const download = useFormAction(async () => {
    const link = await api<DownloadLink>(`/manuscripts/${manuscriptId}/versions/${v.id}/download-link`, { method: "POST" });
    window.location.assign(link.url); // served as an attachment, so this page stays open
  });
  const facts = [
    v.format.toUpperCase(),
    formatBytes(v.size_bytes),
    v.page_count !== null && plural(v.page_count, "page"),
    v.word_count !== null && `${formatNumber(v.word_count)} ${v.word_count === 1 ? "word" : "words"}`,
  ].filter(Boolean);
  return (
    <li className="px-5 py-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1">
          <h3 className="flex flex-wrap items-center gap-2 font-medium">
            Version {v.version_number}
            {latest && <Badge tone="info">Latest</Badge>}
            {v.scan_status === "clean" ? <Badge tone="success">Malware scan passed</Badge> : <Badge>Not scanned for malware</Badge>}
          </h3>
          <p className="mt-1 break-all">{v.original_filename}</p>
          <p className="text-sm text-ink-2">
            {facts.join(", ")}. Uploaded {formatDateTime(v.created_at)}
          </p>
          {v.extraction_status === "failed" && (
            <p className="mt-2 max-w-prose text-sm text-amber">{jobErrors[v.extraction_error ?? ""] ?? jobErrors.unreadable}</p>
          )}
          {v.note && <p className="mt-2 max-w-prose border-l-2 border-l-teal pl-3 break-words">{v.note}</p>}
          <details className="mt-2 text-[0.8125rem] text-ink-2">
            <summary className="w-fit cursor-pointer">Document identifier</summary>
            <p className="mt-1 font-mono break-all">SHA-256 {v.sha256}</p>
          </details>
        </div>
        <Button variant="secondary" size="sm" pending={download.pending} onClick={() => download.run()} aria-label={`Download version ${v.version_number}`}>
          <Download aria-hidden /> Download
        </Button>
      </div>
      {download.error && (
        <Alert tone="danger" className="mt-3">
          {download.error.message}
        </Alert>
      )}
    </li>
  );
}

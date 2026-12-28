"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Button } from "@/components/ui/button";
import { Pagination, QueryView, Table } from "@/components/ui/query";
import { Card, EmptyState, PageHeader } from "@/components/ui/surface";
import { useSession } from "@/hooks/use-session";
import { api } from "@/services/api";
import { formatDate, plural } from "@/services/utils";
import type { ManuscriptSummary, Page } from "@/types/api";

const LIMIT = 20;

export default function ManuscriptsPage() {
  return (
    <Suspense>
      <Manuscripts />
    </Suspense>
  );
}

function Manuscripts() {
  const { can, me } = useSession();
  const q = useSearchParams().get("q") ?? "";
  const canCreate = can("manuscripts:create");
  return (
    <>
      <PageHeader
        title="Manuscripts"
        description={q ? <>Titles containing “{q}”</> : undefined}
        action={
          <>
            {q && (
              <Button asChild variant="secondary">
                <Link href="/manuscripts">Clear search</Link>
              </Button>
            )}
            {canCreate && (
              <Button asChild>
                <Link href="/manuscripts/new">Add manuscript</Link>
              </Button>
            )}
          </>
        }
      />
      <Card>
        <List key={q} q={q} canCreate={canCreate} myId={me?.id} />
      </Card>
    </>
  );
}

function List({ q, canCreate, myId }: { q: string; canCreate: boolean; myId?: string }) {
  const { membership } = useSession();
  const [offset, setOffset] = useState(0);
  const query = useQuery({
    queryKey: ["manuscripts", membership?.organisation_id, q, offset],
    queryFn: () =>
      api<Page<ManuscriptSummary>>(
        `/manuscripts?${new URLSearchParams({ limit: String(LIMIT), offset: String(offset), ...(q && { q }) })}`,
      ),
    placeholderData: keepPreviousData,
  });
  return (
    <QueryView query={query}>
      {(page) =>
        page.total === 0 ? (
          q ? (
            <EmptyState title="No titles match">Check the spelling, or search for a shorter part of the title.</EmptyState>
          ) : (
            <EmptyState
              title={canCreate ? "Add your first manuscript" : "Nothing assigned to you"}
              action={
                canCreate && (
                  <Button asChild>
                    <Link href="/manuscripts/new">Add manuscript</Link>
                  </Button>
                )
              }
            >
              {canCreate
                ? "Upload a PDF, DOCX, ODT, RTF, LaTeX or text file, or paste your text."
                : "Manuscripts appear here once you accept a review assignment."}
            </EmptyState>
          )
        ) : (
          <>
            <Table label="Manuscripts" head={["Title", "Latest version", "Uploaded by", "Updated"]}>
              {page.items.map((m) => (
                <tr key={m.id}>
                  <td className="min-w-56">
                    <Link href={`/manuscripts/${m.id}`} className="font-medium break-words hover:underline">
                      {m.title}
                    </Link>
                    {m.discipline && <span className="block text-ink-2">{m.discipline}</span>}
                  </td>
                  <td className="whitespace-nowrap">
                    {m.latest_version.format.toUpperCase()}
                    <span className="block text-ink-2">{plural(m.version_count, "version")}</span>
                  </td>
                  <td>{m.owner.id === myId ? "You" : m.owner.full_name}</td>
                  <td className="whitespace-nowrap">{formatDate(m.updated_at)}</td>
                </tr>
              ))}
            </Table>
            <Pagination {...page} onChange={setOffset} />
          </>
        )
      }
    </QueryView>
  );
}

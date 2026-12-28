"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { DownloadReport } from "@/components/app/similarity/result";
import { Pagination, QueryView, Table } from "@/components/ui/query";
import { Card, EmptyState, PageHeader } from "@/components/ui/surface";
import { useSession } from "@/hooks/use-session";
import { api } from "@/services/api";
import { formatDateTime } from "@/services/utils";
import type { Page, Report } from "@/types/api";

const LIMIT = 20;

export default function ReportsPage() {
  const { membership } = useSession();
  const [offset, setOffset] = useState(0);
  const query = useQuery({
    queryKey: ["reports", membership?.organisation_id, offset],
    queryFn: () => api<Page<Report>>(`/reports?limit=${LIMIT}&offset=${offset}`),
    placeholderData: keepPreviousData,
  });
  return (
    <>
      <PageHeader title="Reports" description="Each report is fixed when it is created. Anyone holding one can confirm that it is genuine with its code." />
      <Card>
        <QueryView query={query}>
          {(page) =>
            page.total === 0 ? (
              <EmptyState title="No reports yet">Open a manuscript, run a similarity check, then create a PDF report from the result.</EmptyState>
            ) : (
              <>
                <Table label="Reports" head={["Manuscript", "Shared wording", "Code", "Created", "File"]}>
                  {page.items.map((r) => (
                    <tr key={r.id}>
                      <td className="min-w-56">
                        <Link href={`/manuscripts/${r.manuscript_id}`} className="font-medium break-words hover:underline">
                          {r.manuscript_title}
                        </Link>
                        <span className="block text-ink-2">Version {r.version_number}</span>
                      </td>
                      <td className="tabular-nums">{r.percent}%</td>
                      <td className="font-mono whitespace-nowrap">
                        <Link href={`/verify/${r.verification_code}`} className="hover:underline">
                          {r.verification_code}
                        </Link>
                      </td>
                      <td className="whitespace-nowrap">{formatDateTime(r.created_at)}</td>
                      <td>
                        <DownloadReport id={r.id} size="sm" label={`Download report ${r.verification_code}`} />
                      </td>
                    </tr>
                  ))}
                </Table>
                <Pagination {...page} onChange={setOffset} />
              </>
            )
          }
        </QueryView>
      </Card>
    </>
  );
}

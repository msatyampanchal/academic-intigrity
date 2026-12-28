"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Pagination, QueryView, Table } from "@/components/ui/query";
import { Card, CardHeader } from "@/components/ui/surface";
import { useSession } from "@/hooks/use-session";
import { describeAction } from "@/services/activity";
import { api } from "@/services/api";
import { formatDateTime } from "@/services/utils";
import type { AuditEntry, Page } from "@/types/api";

export function AuditTable({ path, description }: { path: string; description: string }) {
  const { membership } = useSession();
  const [offset, setOffset] = useState(0);
  const query = useQuery({
    queryKey: ["organisation", membership?.organisation_id, "audit", path, offset],
    queryFn: () => api<Page<AuditEntry>>(`${path}?limit=20&offset=${offset}`),
    placeholderData: keepPreviousData,
  });
  return (
    <Card>
      <CardHeader title="Audit log" description={`${description} Entries cannot be edited or deleted.`} />
      <QueryView query={query}>
        {(page) =>
          page.total === 0 ? (
            <p className="px-5 py-6 text-ink-2">Nothing recorded yet.</p>
          ) : (
            <>
              <Table label="Audit log" head={["When", "Who", "Action", "Address"]}>
                {page.items.map((a) => (
                  <tr key={a.id}>
                    <td className="whitespace-nowrap">{formatDateTime(a.created_at)}</td>
                    <td>{a.actor_name ?? (a.action.endsWith("_failed") ? "Unknown" : "System")}</td>
                    <td>{describeAction(a.action)}</td>
                    <td className="whitespace-nowrap text-ink-2">{a.ip_address ?? "Not recorded"}</td>
                  </tr>
                ))}
              </Table>
              <Pagination {...page} onChange={setOffset} />
            </>
          )
        }
      </QueryView>
    </Card>
  );
}

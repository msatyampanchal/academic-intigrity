"use client";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { SearchBox } from "@/components/app/search-box";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Pagination, QueryView, Table } from "@/components/ui/query";
import { Badge, Card, PageHeader } from "@/components/ui/surface";
import { useSession } from "@/hooks/use-session";
import { api } from "@/services/api";
import { formatDate, formatDateTime } from "@/services/utils";
import type { AdminUser, Page } from "@/types/api";

export default function AdminUsers() {
  const { me } = useSession();
  const client = useQueryClient();
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [target, setTarget] = useState<AdminUser | null>(null);
  const query = useQuery({
    queryKey: ["admin", "users", q, offset],
    queryFn: () => api<Page<AdminUser>>(`/admin/users?${new URLSearchParams({ limit: "20", offset: String(offset), ...(q && { q }) })}`),
    placeholderData: keepPreviousData,
  });
  return (
    <>
      <PageHeader
        title="Users"
        action={
          <SearchBox
            label="Search users"
            onChange={(value) => {
              setQ(value);
              setOffset(0);
            }}
          />
        }
      />
      <Card>
        <QueryView query={query}>
          {(page) =>
            page.total === 0 ? (
              <p className="px-5 py-6 text-ink-2">No users match “{q}”.</p>
            ) : (
              <>
                <Table label="Users" head={["User", "Status", "Two-step", "Joined", "Last sign-in", "Actions"]}>
                  {page.items.map((u) => (
                    <tr key={u.id}>
                      <td>
                        <span className="font-medium">{u.full_name}</span>
                        {u.platform_role && <> <Badge tone="info">Super administrator</Badge></>}
                        <span className="block text-ink-2">{u.email}</span>
                      </td>
                      <td>
                        {u.suspended_at ? (
                          <Badge tone="danger">Suspended</Badge>
                        ) : u.email_verified_at ? (
                          <Badge tone="success">Active</Badge>
                        ) : (
                          <Badge tone="warning">Email unconfirmed</Badge>
                        )}
                      </td>
                      <td>{u.mfa_enabled ? "On" : "Off"}</td>
                      <td className="whitespace-nowrap">{formatDate(u.created_at)}</td>
                      <td className="whitespace-nowrap">{u.last_login_at ? formatDateTime(u.last_login_at) : "Never"}</td>
                      <td>
                        {u.id !== me?.id && (
                          <Button size="sm" variant="secondary" onClick={() => setTarget(u)} aria-label={`${u.suspended_at ? "Reinstate" : "Suspend"} ${u.full_name}`}>
                            {u.suspended_at ? "Reinstate" : "Suspend"}
                          </Button>
                        )}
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
      {target && (
        <ConfirmDialog
          open
          onOpenChange={() => setTarget(null)}
          title={`${target.suspended_at ? "Reinstate" : "Suspend"} ${target.full_name}?`}
          description={
            target.suspended_at
              ? "They will be able to sign in again."
              : "They are signed out of every device at once and cannot sign in. Their manuscripts are kept."
          }
          confirm={target.suspended_at ? "Reinstate user" : "Suspend user"}
          onConfirm={async () => {
            await api(`/admin/users/${target.id}`, { method: "PATCH", json: { suspended: !target.suspended_at } });
            await client.invalidateQueries({ queryKey: ["admin"] });
          }}
        />
      )}
    </>
  );
}

"use client";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { SearchBox } from "@/components/app/search-box";
import { ActionForm } from "@/components/auth-form";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { SelectField, TextField } from "@/components/ui/field";
import { Pagination, QueryView, Table } from "@/components/ui/query";
import { Badge, Card, EmptyState, PageHeader } from "@/components/ui/surface";
import { useFormAction } from "@/hooks/use-form-action";
import { api } from "@/services/api";
import { formatDate } from "@/services/utils";
import type { Organisation, Page } from "@/types/api";

const kinds = { institution: "Institution", journal: "Journal", publisher: "Publisher", personal: "Personal" };

export default function AdminOrganisations() {
  const client = useQueryClient();
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [creating, setCreating] = useState(false);
  const [target, setTarget] = useState<Organisation | null>(null);
  const refresh = () => client.invalidateQueries({ queryKey: ["admin"] });
  const query = useQuery({
    queryKey: ["admin", "organisations", q, offset],
    queryFn: () =>
      api<Page<Organisation>>(`/admin/organisations?${new URLSearchParams({ limit: "20", offset: String(offset), ...(q && { q }) })}`),
    placeholderData: keepPreviousData,
  });
  const create = useFormAction(async (data: FormData) => {
    await api("/admin/organisations", { json: Object.fromEntries(data) });
    await refresh();
    setCreating(false);
  });
  return (
    <>
      <PageHeader
        title="Organisations"
        action={
          <>
            <SearchBox
              label="Search organisations"
              onChange={(value) => {
                setQ(value);
                setOffset(0);
              }}
            />
            <Button onClick={() => setCreating(true)}>Create organisation</Button>
          </>
        }
      />
      <Card>
        <QueryView query={query}>
          {(page) =>
            page.total === 0 ? (
              <EmptyState title={q ? "No organisations match" : "No organisations yet"}>
                {q ? "Try a shorter part of the name." : "Create one for a university, journal or publisher."}
              </EmptyState>
            ) : (
              <>
                <Table label="Organisations" head={["Name", "Type", "Members", "Status", "Created", "Actions"]}>
                  {page.items.map((o) => (
                    <tr key={o.id}>
                      <td className="font-medium">{o.name}</td>
                      <td>{kinds[o.kind]}</td>
                      <td className="tabular-nums">{o.members}</td>
                      <td>{o.suspended_at ? <Badge tone="danger">Suspended</Badge> : <Badge tone="success">Active</Badge>}</td>
                      <td className="whitespace-nowrap">{formatDate(o.created_at)}</td>
                      <td>
                        <Button size="sm" variant="secondary" onClick={() => setTarget(o)} aria-label={`${o.suspended_at ? "Reinstate" : "Suspend"} ${o.name}`}>
                          {o.suspended_at ? "Reinstate" : "Suspend"}
                        </Button>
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
      <Dialog open={creating} onOpenChange={setCreating} title="Create organisation" description="Its first administrator is invited by email.">
        <ActionForm action={create.run} pending={create.pending} error={create.error} submit="Create and invite">
          <TextField label="Name" name="name" error={create.fields.name} />
          <SelectField label="Type" name="kind" error={create.fields.kind}>
            <option value="institution">Institution</option>
            <option value="journal">Journal</option>
            <option value="publisher">Publisher</option>
          </SelectField>
          <TextField label="Administrator’s email" name="admin_email" type="email" error={create.fields.admin_email} />
        </ActionForm>
      </Dialog>
      {target && (
        <ConfirmDialog
          open
          onOpenChange={() => setTarget(null)}
          title={`${target.suspended_at ? "Reinstate" : "Suspend"} ${target.name}?`}
          description={target.suspended_at ? "Members regain access at once." : "Members lose access at once. Nothing is deleted."}
          confirm={target.suspended_at ? "Reinstate organisation" : "Suspend organisation"}
          onConfirm={async () => {
            await api(`/admin/organisations/${target.id}`, { method: "PATCH", json: { suspended: !target.suspended_at } });
            await refresh();
          }}
        />
      )}
    </>
  );
}

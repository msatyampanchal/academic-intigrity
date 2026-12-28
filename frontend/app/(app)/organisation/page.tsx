"use client";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { AuditTable } from "@/components/app/audit-table";
import { RetentionCard } from "@/components/app/retention-form";
import { SearchBox } from "@/components/app/search-box";
import { ActionForm } from "@/components/auth-form";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { SelectField, TextField } from "@/components/ui/field";
import { Pagination, QueryView, Table } from "@/components/ui/query";
import { Alert, Badge, Card, CardHeader, EmptyState, PageHeader } from "@/components/ui/surface";
import { useFormAction } from "@/hooks/use-form-action";
import { useSession } from "@/hooks/use-session";
import { api } from "@/services/api";
import { formatDate, plural } from "@/services/utils";
import type { Department, Invitation, Member, Page, Role } from "@/types/api";

/** Query keys start with the organisation, so one organisation's data can never answer for another. */
function useOrgQuery<T>(name: string, path: string, enabled = true) {
  const { membership } = useSession();
  return useQuery({
    queryKey: ["organisation", membership?.organisation_id, name, path],
    queryFn: () => api<T>(`/organisation${path}`),
    enabled,
    placeholderData: keepPreviousData,
  });
}

export default function OrganisationPage() {
  const { membership, can } = useSession();
  const manage = can("members:manage");
  const roles = useOrgQuery<Role[]>("roles", "/grantable-roles", manage);
  const departments = useOrgQuery<Department[]>("departments", "/departments", can("members:read"));
  const [inviting, setInviting] = useState(false);

  if (!can("members:read")) {
    return <EmptyState title="No organisation to manage">Switch to an organisation you administer to see its members.</EmptyState>;
  }
  return (
    <>
      <PageHeader
        title={membership?.name ?? "Organisation"}
        action={manage && <Button onClick={() => setInviting(true)}>Invite member</Button>}
      />
      <div className="space-y-6">
        <Members roles={roles.data ?? []} departments={departments.data ?? []} manage={manage} />
        {manage && <Invitations />}
        {can("departments:manage") && <Departments />}
        {can("retention:manage") && <RetentionCard />}
        {can("org_audit:read") && (
          <AuditTable path="/organisation/audit-log" description="Every upload, download, deletion and membership change." />
        )}
      </div>
      <Dialog open={inviting} onOpenChange={setInviting} title="Invite member" description="They get an email with a link that expires in 7 days.">
        <InviteForm roles={roles.data ?? []} departments={departments.data ?? []} onDone={() => setInviting(false)} />
      </Dialog>
    </>
  );
}

function useRefresh() {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: ["organisation"] });
}

function DepartmentSelect({ departments, ...props }: { departments: Department[] } & React.ComponentProps<"select">) {
  return (
    <SelectField label="Department (optional)" name="department_id" {...props}>
      <option value="">None</option>
      {departments.map((d) => (
        <option key={d.id} value={d.id}>
          {d.name}
        </option>
      ))}
    </SelectField>
  );
}

function InviteForm({ roles, departments, onDone }: { roles: Role[]; departments: Department[]; onDone: () => void }) {
  const refresh = useRefresh();
  const form = useFormAction(async (data: FormData) => {
    await api("/organisation/invitations", {
      json: { email: data.get("email"), role: data.get("role"), department_id: data.get("department_id") || null },
    });
    await refresh();
    onDone();
  });
  return (
    <ActionForm action={form.run} pending={form.pending} error={form.error} submit="Send invitation">
      <TextField label="Email" name="email" type="email" error={form.fields.email} />
      <SelectField label="Role" name="role" error={form.fields.role}>
        {roles.map((r) => (
          <option key={r.key} value={r.key}>
            {r.name}
          </option>
        ))}
      </SelectField>
      {departments.length > 0 && <DepartmentSelect departments={departments} />}
    </ActionForm>
  );
}

function Members({ roles, departments, manage }: { roles: Role[]; departments: Department[]; manage: boolean }) {
  const { me } = useSession();
  const refresh = useRefresh();
  const [offset, setOffset] = useState(0);
  const [q, setQ] = useState("");
  const [editing, setEditing] = useState<Member | null>(null);
  const [removing, setRemoving] = useState<Member | null>(null);
  const query = useOrgQuery<Page<Member>>("members", `/members?${new URLSearchParams({ limit: "20", offset: String(offset), ...(q && { q }) })}`);
  const grantable = new Set(roles.map((r) => r.key));

  return (
    <Card>
      <CardHeader
        title="Members"
        action={
          <SearchBox
            label="Search members"
            onChange={(value) => {
              setQ(value);
              setOffset(0);
            }}
          />
        }
      />
      <QueryView query={query}>
        {(page) =>
          page.total === 0 ? (
            <p className="px-5 py-6 text-ink-2">No members match “{q}”.</p>
          ) : (
            <>
              <Table label="Members" head={["Name", "Roles", "Department", "Joined", ...(manage ? ["Actions"] : [])]}>
                {page.items.map((m) => (
                  <tr key={m.id}>
                    <td>
                      <span className="font-medium">{m.user.full_name}</span>
                      {m.user.id === me?.id && " (you)"}
                      <span className="block text-ink-2">{m.user.email}</span>
                    </td>
                    <td>
                      <span className="flex flex-wrap gap-1">
                        {m.roles.map((r) => (
                          <Badge key={r.key}>{r.name}</Badge>
                        ))}
                      </span>
                    </td>
                    <td>{m.department?.name ?? "None"}</td>
                    <td className="whitespace-nowrap">{formatDate(m.created_at)}</td>
                    {manage && (
                      <td className="whitespace-nowrap">
                        {m.user.id !== me?.id && m.roles.every((r) => grantable.has(r.key)) && (
                          <span className="flex gap-1">
                            <Button size="sm" variant="secondary" onClick={() => setEditing(m)} aria-label={`Edit ${m.user.full_name}`}>
                              Edit
                            </Button>
                            <Button size="sm" variant="ghost" onClick={() => setRemoving(m)} aria-label={`Remove ${m.user.full_name}`}>
                              Remove
                            </Button>
                          </span>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </Table>
              <Pagination {...page} onChange={setOffset} />
            </>
          )
        }
      </QueryView>
      {editing && (
        <Dialog open onOpenChange={() => setEditing(null)} title={`Edit ${editing.user.full_name}`}>
          <EditMember member={editing} roles={roles} departments={departments} onDone={() => setEditing(null)} />
        </Dialog>
      )}
      {removing && (
        <ConfirmDialog
          open
          onOpenChange={() => setRemoving(null)}
          title={`Remove ${removing.user.full_name}?`}
          description="They lose access to this organisation at once. Manuscripts they uploaded here stay with the organisation."
          confirm="Remove member"
          onConfirm={async () => {
            await api(`/organisation/members/${removing.id}`, { method: "DELETE" });
            await refresh();
          }}
        />
      )}
    </Card>
  );
}

function EditMember({ member, roles, departments, onDone }: {
  member: Member;
  roles: Role[];
  departments: Department[];
  onDone: () => void;
}) {
  const refresh = useRefresh();
  const form = useFormAction(async (data: FormData) => {
    await api(`/organisation/members/${member.id}`, {
      method: "PATCH",
      json: { roles: data.getAll("roles"), department_id: data.get("department_id") || null },
    });
    await refresh();
    onDone();
  });
  const held = new Set(member.roles.map((r) => r.key));
  return (
    <ActionForm action={form.run} pending={form.pending} error={form.error} submit="Save member">
      <fieldset className="space-y-2">
        <legend className="mb-1.5 text-sm font-medium">Roles</legend>
        {roles.map((r) => (
          <label key={r.key} className="flex items-center gap-3">
            <input type="checkbox" name="roles" value={r.key} defaultChecked={held.has(r.key)} className="size-4 accent-primary" />
            {r.name}
          </label>
        ))}
        {form.fields.roles && <p className="text-[0.8125rem] text-red">Choose at least one role.</p>}
      </fieldset>
      <DepartmentSelect departments={departments} defaultValue={member.department?.id ?? ""} />
    </ActionForm>
  );
}

function Invitations() {
  const refresh = useRefresh();
  const query = useOrgQuery<Invitation[]>("invitations", "/invitations");
  const withdraw = useFormAction(async (id: string) => {
    await api(`/organisation/invitations/${id}`, { method: "DELETE" });
    await refresh();
  });
  if (query.data?.length === 0) return null;
  return (
    <Card>
      <CardHeader title="Open invitations" />
      {withdraw.error && (
        <Alert tone="danger" className="m-5">
          {withdraw.error.message}
        </Alert>
      )}
      <QueryView query={query} rows={2}>
        {(items) => (
          <Table label="Open invitations" head={["Email", "Role", "Expires", "Actions"]}>
            {items.map((i) => (
              <tr key={i.id}>
                <td className="font-medium">{i.email}</td>
                <td>{i.role.name}</td>
                <td className="whitespace-nowrap">{formatDate(i.expires_at)}</td>
                <td>
                  <Button size="sm" variant="secondary" disabled={withdraw.pending} onClick={() => withdraw.run(i.id)} aria-label={`Withdraw invitation to ${i.email}`}>
                    Withdraw
                  </Button>
                </td>
              </tr>
            ))}
          </Table>
        )}
      </QueryView>
    </Card>
  );
}

function Departments() {
  const refresh = useRefresh();
  const [added, setAdded] = useState(0);
  const [removing, setRemoving] = useState<Department | null>(null);
  const query = useOrgQuery<Department[]>("departments", "/departments");
  const add = useFormAction(async (data: FormData) => {
    await api("/organisation/departments", { json: Object.fromEntries(data) });
    await refresh();
    setAdded((n) => n + 1); // remounts the form, which clears it
  });
  return (
    <Card>
      <CardHeader title="Departments" />
      <QueryView query={query} rows={2}>
        {(items) => (
          <ul className="divide-y">
            {items.map((d) => (
              <li key={d.id} className="flex items-center justify-between gap-4 px-5 py-3">
                <span>
                  {d.name} <span className="text-sm text-ink-2">{plural(d.members, "member")}</span>
                </span>
                <Button size="sm" variant="ghost" onClick={() => setRemoving(d)} aria-label={`Delete ${d.name}`}>
                  Delete
                </Button>
              </li>
            ))}
          </ul>
        )}
      </QueryView>
      <div className="border-t p-5">
        <ActionForm key={added} action={add.run} pending={add.pending} error={add.error} submit="Add department">
          <TextField label="New department" name="name" className="max-w-sm" error={add.fields.name} />
        </ActionForm>
      </div>
      {removing && (
        <ConfirmDialog
          open
          onOpenChange={() => setRemoving(null)}
          title={`Delete ${removing.name}?`}
          description="Its members stay in the organisation without a department."
          confirm="Delete department"
          onConfirm={async () => {
            await api(`/organisation/departments/${removing.id}`, { method: "DELETE" });
            await refresh();
          }}
        />
      )}
    </Card>
  );
}

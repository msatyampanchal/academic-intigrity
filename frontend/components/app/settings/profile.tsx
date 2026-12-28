"use client";

import { useState } from "react";
import { ActionForm } from "@/components/auth-form";
import { TextField } from "@/components/ui/field";
import { Alert, Card, CardHeader } from "@/components/ui/surface";
import { useFormAction } from "@/hooks/use-form-action";
import { useSession } from "@/hooks/use-session";
import { api } from "@/services/api";

export function ProfileSettings() {
  const { me, reload } = useSession();
  const [saved, setSaved] = useState(false);
  const form = useFormAction(async (data: FormData) => {
    setSaved(false);
    await api("/me", { method: "PATCH", json: Object.fromEntries(data) });
    await reload();
    setSaved(true);
  });
  if (!me) return null;
  return (
    <Card>
      <CardHeader title="Profile" description={`Signed in as ${me.email}`} />
      <div className="p-5">
        <ActionForm action={form.run} pending={form.pending} error={form.error} submit="Save profile">
          {saved && <Alert tone="success">Profile saved.</Alert>}
          <TextField label="Full name" name="full_name" defaultValue={me.full_name} autoComplete="name" error={form.fields.full_name} />
          <TextField label="Affiliation (optional)" name="affiliation" defaultValue={me.affiliation ?? ""} autoComplete="organization" error={form.fields.affiliation} />
          <TextField label="ORCID iD (optional)" name="orcid" defaultValue={me.orcid ?? ""} hint="For example 0000-0002-1825-0097" error={form.fields.orcid} />
        </ActionForm>
      </div>
    </Card>
  );
}

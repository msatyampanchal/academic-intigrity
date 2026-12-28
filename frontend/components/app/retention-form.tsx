"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ActionForm } from "@/components/auth-form";
import { SelectField } from "@/components/ui/field";
import { QueryView } from "@/components/ui/query";
import { Alert, Card, CardHeader } from "@/components/ui/surface";
import { useFormAction } from "@/hooks/use-form-action";
import { useSession } from "@/hooks/use-session";
import { api } from "@/services/api";
import type { Retention } from "@/types/api";

const presets = [30, 90, 180, 365, 1095, 1825];

export function RetentionCard() {
  const { membership, can } = useSession();
  const query = useQuery({
    queryKey: ["retention", membership?.organisation_id],
    queryFn: () => api<Retention>("/organisation/retention"),
  });
  return (
    <Card>
      <CardHeader
        title={`Retention in ${membership?.name}`}
        description="How long manuscripts are kept after their last version was added."
      />
      <QueryView query={query} rows={1}>
        {({ manuscript_retention_days: days }) =>
          can("retention:manage") ? (
            <RetentionForm key={days} days={days} />
          ) : (
            <p className="p-5">{days ? `Manuscripts are deleted after ${days} days.` : "Manuscripts are kept until their owner deletes them."}</p>
          )
        }
      </QueryView>
    </Card>
  );
}

function RetentionForm({ days }: { days: number | null }) {
  const client = useQueryClient();
  const [value, setValue] = useState(days === null ? "" : String(days));
  const save = useFormAction(async () => {
    await api("/organisation/retention", { method: "PUT", json: { manuscript_retention_days: value ? Number(value) : null } });
    await client.invalidateQueries();
  });
  const options = days && !presets.includes(days) ? [...presets, days].sort((a, b) => a - b) : presets;
  const shorter = value !== "" && (days === null || Number(value) < days);
  return (
    <div className="p-5">
      <ActionForm action={() => save.run()} pending={save.pending} error={save.error} submit="Save retention period">
        <SelectField label="Delete manuscripts after" value={value} onChange={(e) => setValue(e.target.value)} className="max-w-xs">
          <option value="">Never. Keep until deleted</option>
          {options.map((d) => (
            <option key={d} value={d}>
              {d % 365 === 0 ? `${d / 365} ${d === 365 ? "year" : "years"}` : `${d} days`}
            </option>
          ))}
        </SelectField>
        {shorter && (
          <Alert tone="warning">
            Manuscripts already older than {value} days will be permanently deleted within an hour of saving.
          </Alert>
        )}
      </ActionForm>
    </div>
  );
}

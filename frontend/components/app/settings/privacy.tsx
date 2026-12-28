"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { Switch } from "radix-ui";
import { RetentionCard } from "@/components/app/retention-form";
import { QueryView } from "@/components/ui/query";
import { Alert, Card, CardHeader } from "@/components/ui/surface";
import { useFormAction } from "@/hooks/use-form-action";
import { api } from "@/services/api";
import { formatDate } from "@/services/utils";
import type { Consent } from "@/types/api";

const copy: Partial<Record<Consent["consent_type"], [string, string]>> = {
  external_processing: [
    "External analysis providers",
    "Allow manuscript text to be sent to a named outside provider when an analysis needs one.",
  ],
  shared_similarity_index: [
    "Shared comparison index",
    "Allow your manuscripts to be compared against other users’ submissions.",
  ],
  model_training: ["Model training and evaluation", "Allow your manuscripts to be used to improve detection models."],
};

export function PrivacySettings() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["consents"], queryFn: () => api<Consent[]>("/me/consents") });
  const change = useFormAction(async (consent_type: string, granted: boolean) => {
    client.setQueryData(["consents"], await api<Consent[]>("/me/consents", { method: "PUT", json: { consent_type, granted } }));
  });
  return (
    <>
      <Card>
        <CardHeader
          title="Optional uses of your manuscripts"
          description="All off unless you turn them on. No current feature uses any of them; your choice will apply when one does."
        />
        {change.error && (
          <Alert tone="danger" className="m-5">
            {change.error.message}
          </Alert>
        )}
        <QueryView query={query} rows={3}>
          {(consents) => (
            <ul className="divide-y">
              {consents.map((c) => {
                const [title, body] = copy[c.consent_type] ?? [c.consent_type, ""];
                return (
                  <li key={c.consent_type} className="flex items-start justify-between gap-6 px-5 py-4">
                    <div>
                      <p id={c.consent_type} className="font-medium">
                        {title}
                      </p>
                      <p className="max-w-prose text-sm text-ink-2">{body}</p>
                      {c.updated_at && <p className="mt-1 text-[0.8125rem] text-ink-2">Changed {formatDate(c.updated_at)}</p>}
                    </div>
                    <Switch.Root
                      checked={c.granted}
                      disabled={change.pending}
                      onCheckedChange={(on) => change.run(c.consent_type, on)}
                      aria-labelledby={c.consent_type}
                      className="mt-1 h-6 w-11 shrink-0 rounded-full border border-control bg-sunken p-0.5 data-[state=checked]:border-primary data-[state=checked]:bg-primary"
                    >
                      <Switch.Thumb className="block size-[1.125rem] rounded-full bg-control transition-transform data-[state=checked]:translate-x-5 data-[state=checked]:bg-white" />
                    </Switch.Root>
                  </li>
                );
              })}
            </ul>
          )}
        </QueryView>
      </Card>
      <RetentionCard />
      <p className="text-sm text-ink-2">
        See the{" "}
        <Link href="/privacy" className="text-link underline underline-offset-4">
          privacy policy
        </Link>{" "}
        for what is stored and who can see it.
      </p>
    </>
  );
}

"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { QRCodeSVG } from "qrcode.react";
import { useState } from "react";
import { ActionForm } from "@/components/auth-form";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import { QueryView } from "@/components/ui/query";
import { Alert, Badge, Card, CardHeader } from "@/components/ui/surface";
import { useFormAction } from "@/hooks/use-form-action";
import { useSession } from "@/hooks/use-session";
import { api } from "@/services/api";
import { formatDateTime } from "@/services/utils";
import type { Device } from "@/types/api";

export function SecuritySettings() {
  return (
    <>
      <TwoStep />
      <PasswordForm />
      <Devices />
    </>
  );
}

function TwoStep() {
  const { me, reload } = useSession();
  const [uri, setUri] = useState<string | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const [disabling, setDisabling] = useState(false);
  const enabled = me?.mfa_enabled ?? false;

  const begin = useFormAction(async () => {
    setUri((await api<{ otpauth_uri: string }>("/me/mfa/setup", { method: "POST" })).otpauth_uri);
  });
  const enable = useFormAction(async (data: FormData) => {
    const result = await api<{ recovery_codes: string[] }>("/me/mfa/enable", { json: Object.fromEntries(data) });
    setCodes(result.recovery_codes);
    setUri(null);
    await reload();
  });
  const disable = useFormAction(async (data: FormData) => {
    await api("/me/mfa/disable", { json: Object.fromEntries(data) });
    setDisabling(false);
    await reload();
  });

  return (
    <Card>
      <CardHeader
        title="Two-step verification"
        description="Ask for a code from an authenticator app as well as your password."
        action={enabled ? <Badge tone="success">On</Badge> : <Badge>Off</Badge>}
      />
      <div className="p-5">
        {codes ? (
          <div className="space-y-4">
            <Alert tone="warning" title="Save your recovery codes now">
              Each one signs you in once if you lose your device. They will not be shown again.
            </Alert>
            <ul aria-label="Recovery codes" className="grid max-w-sm grid-cols-2 gap-x-6 gap-y-1 font-mono text-sm">
              {codes.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
            <Button onClick={() => setCodes(null)}>I have saved them</Button>
          </div>
        ) : uri ? (
          <ActionForm
            action={enable.run}
            pending={enable.pending}
            error={enable.error}
            submit="Turn on"
            footer={
              <Button variant="ghost" onClick={() => setUri(null)}>
                Cancel
              </Button>
            }
          >
            <p>Scan this with your authenticator app, then enter the 6-digit code it shows.</p>
            <div className="w-fit rounded-md bg-white p-3">
              <QRCodeSVG value={uri} size={168} title="Authenticator set-up code" />
            </div>
            <details className="text-sm">
              <summary className="cursor-pointer text-ink-2">Cannot scan it?</summary>
              <p className="mt-2">
                Enter this key: <code className="font-mono break-all">{new URL(uri).searchParams.get("secret")}</code>
              </p>
            </details>
            <TextField label="Code" name="code" inputMode="numeric" autoComplete="one-time-code" className="max-w-40" error={enable.fields.code} />
          </ActionForm>
        ) : disabling ? (
          <ActionForm
            action={disable.run}
            pending={disable.pending}
            error={disable.error}
            submit="Turn off"
            footer={
              <Button variant="ghost" onClick={() => setDisabling(false)}>
                Cancel
              </Button>
            }
          >
            <TextField label="Password" name="password" type="password" autoComplete="current-password" error={disable.fields.password} />
            <TextField label="Code or recovery code" name="code" autoComplete="one-time-code" error={disable.fields.code} />
          </ActionForm>
        ) : enabled ? (
          <Button variant="secondary" onClick={() => setDisabling(true)}>
            Turn off
          </Button>
        ) : (
          <div className="space-y-3">
            {begin.error && <Alert tone="danger">{begin.error.message}</Alert>}
            <Button pending={begin.pending} onClick={() => begin.run()}>
              Set up
            </Button>
          </div>
        )}
      </div>
    </Card>
  );
}

function PasswordForm() {
  const [saves, setSaves] = useState(0);
  const client = useQueryClient();
  const form = useFormAction(async (data: FormData) => {
    await api("/me/password", { json: Object.fromEntries(data) });
    await client.invalidateQueries({ queryKey: ["devices"] });
    setSaves((n) => n + 1);
  });
  return (
    <Card>
      <CardHeader title="Password" description="Changing it signs out your other devices." />
      <div className="p-5">
        <ActionForm key={saves} action={form.run} pending={form.pending} error={form.error} submit="Change password">
          {saves > 0 && !form.error && <Alert tone="success">Password changed. Your other devices were signed out.</Alert>}
          <TextField label="Current password" name="current_password" type="password" autoComplete="current-password" error={form.fields.current_password} />
          <TextField label="New password" name="new_password" type="password" autoComplete="new-password" hint="At least 12 characters." error={form.fields.new_password} />
        </ActionForm>
      </div>
    </Card>
  );
}

/** A readable name for a device; the raw user agent stays available as a tooltip. */
function deviceName(agent: string | null): string {
  if (!agent) return "Unknown device";
  const browser = /Edg\//.test(agent) ? "Edge" : /Firefox\//.test(agent) ? "Firefox" : /Chrome\//.test(agent) ? "Chrome" : /Safari\//.test(agent) ? "Safari" : null;
  const system = /iPhone|iPad/.test(agent) ? "iOS" : /Android/.test(agent) ? "Android" : /Windows/.test(agent) ? "Windows" : /Mac OS/.test(agent) ? "macOS" : /Linux/.test(agent) ? "Linux" : null;
  return browser && system ? `${browser} on ${system}` : agent.slice(0, 60);
}

function Devices() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["devices"], queryFn: () => api<Device[]>("/me/sessions") });
  const revoke = useFormAction(async (id: string) => {
    await api(`/me/sessions/${id}`, { method: "DELETE" });
    await client.invalidateQueries({ queryKey: ["devices"] });
  });
  return (
    <Card>
      <CardHeader title="Signed-in devices" />
      {revoke.error && (
        <Alert tone="danger" className="m-5">
          {revoke.error.message}
        </Alert>
      )}
      <QueryView query={query} rows={2}>
        {(devices) => (
          <ul className="divide-y">
            {devices.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 text-sm">
                <div>
                  <p className="font-medium" title={d.user_agent ?? undefined}>
                    {deviceName(d.user_agent)} {d.current && <Badge tone="info">This device</Badge>}
                  </p>
                  <p className="text-ink-2">
                    {d.ip_address ?? "Unknown address"}, last active {formatDateTime(d.rotated_at)}
                  </p>
                </div>
                {!d.current && (
                  <Button size="sm" variant="secondary" disabled={revoke.pending} onClick={() => revoke.run(d.id)}>
                    Sign out
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </QueryView>
    </Card>
  );
}

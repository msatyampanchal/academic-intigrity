"use client";

import Link from "next/link";
import { useState } from "react";
import { ActionForm, AuthHeading } from "@/components/auth-form";
import { TextField } from "@/components/ui/field";
import { useFormAction } from "@/hooks/use-form-action";
import { api } from "@/services/api";

export default function Register() {
  const [sentTo, setSentTo] = useState<string | null>(null);
  const form = useFormAction(async (data: FormData) => {
    await api("/auth/register", {
      json: { ...Object.fromEntries(data), accept_terms: data.get("accept_terms") === "on" },
      auth: false,
    });
    setSentTo(String(data.get("email")));
  });

  if (sentTo) {
    return (
      <AuthHeading title="Check your email">
        If {sentTo} can be registered, a confirmation link is on its way. It expires in 24 hours. If nothing arrives,
        check your spam folder.
      </AuthHeading>
    );
  }
  return (
    <>
      <AuthHeading title="Create account">
        Already registered?{" "}
        <Link href="/login" className="font-medium text-link underline underline-offset-4">
          Sign in
        </Link>
      </AuthHeading>
      <ActionForm action={form.run} pending={form.pending} error={form.error} submit="Create account">
        <TextField label="Full name" name="full_name" autoComplete="name" error={form.fields.full_name} />
        <TextField label="Email" name="email" type="email" autoComplete="username" error={form.fields.email} />
        <TextField
          label="Affiliation (optional)"
          name="affiliation"
          autoComplete="organization"
          error={form.fields.affiliation}
        />
        <TextField
          label="Password"
          name="password"
          type="password"
          autoComplete="new-password"
          hint="At least 12 characters. A few unrelated words work well."
          error={form.fields.password}
        />
        <div>
          <label className="flex items-start gap-3 text-sm">
            <input type="checkbox" name="accept_terms" className="mt-0.5 size-4 accent-primary" />
            <span>
              I agree to the{" "}
              <Link href="/terms" target="_blank" className="text-link underline underline-offset-4">
                terms of service
              </Link>{" "}
              and{" "}
              <Link href="/privacy" target="_blank" className="text-link underline underline-offset-4">
                privacy policy
              </Link>
              .
            </span>
          </label>
          {form.fields.accept_terms && (
            <p className="mt-1.5 text-[0.8125rem] text-red">Tick this box to create an account.</p>
          )}
        </div>
      </ActionForm>
    </>
  );
}

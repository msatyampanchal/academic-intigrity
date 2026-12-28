"use client";

import Link from "next/link";
import { useState } from "react";
import { ActionForm, AuthHeading } from "@/components/auth-form";
import { TextField } from "@/components/ui/field";
import { useFormAction } from "@/hooks/use-form-action";
import { api } from "@/services/api";

export default function ForgotPassword() {
  const [sent, setSent] = useState(false);
  const form = useFormAction(async (data: FormData) => {
    await api("/auth/forgot-password", { json: Object.fromEntries(data), auth: false });
    setSent(true);
  });

  if (sent) {
    return (
      <AuthHeading title="Check your email">
        If that address has an account, a reset link is on its way. It expires in 1 hour.
      </AuthHeading>
    );
  }
  return (
    <>
      <AuthHeading title="Reset your password">We will email you a link to choose a new one.</AuthHeading>
      <ActionForm
        action={form.run}
        pending={form.pending}
        error={form.error}
        submit="Send reset link"
        footer={
          <Link href="/login" className="text-sm text-link underline underline-offset-4">
            Back to sign in
          </Link>
        }
      >
        <TextField label="Email" name="email" type="email" autoComplete="username" error={form.fields.email} />
      </ActionForm>
    </>
  );
}

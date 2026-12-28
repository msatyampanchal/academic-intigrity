"use client";

import Link from "next/link";
import { useState } from "react";
import { ActionForm, AuthHeading } from "@/components/auth-form";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import { useFormAction } from "@/hooks/use-form-action";
import { useHashToken } from "@/hooks/use-hash-token";
import { api } from "@/services/api";

export default function ResetPassword() {
  const token = useHashToken();
  const [done, setDone] = useState(false);
  const form = useFormAction(async (data: FormData) => {
    await api("/auth/reset-password", { json: { token, password: data.get("password") }, auth: false });
    setDone(true);
  });

  if (done) {
    return (
      <>
        <AuthHeading title="Password changed">Every device was signed out. Sign in with your new password.</AuthHeading>
        <Button asChild>
          <Link href="/login">Sign in</Link>
        </Button>
      </>
    );
  }
  if (token === null) {
    return <AuthHeading title="Link incomplete">Open the full link from your password email.</AuthHeading>;
  }
  return (
    <>
      <AuthHeading title="Choose a new password" />
      <ActionForm action={form.run} pending={form.pending} error={form.error} submit="Change password">
        <TextField
          label="New password"
          name="password"
          type="password"
          autoComplete="new-password"
          hint="At least 12 characters."
          error={form.fields.password}
        />
      </ActionForm>
    </>
  );
}

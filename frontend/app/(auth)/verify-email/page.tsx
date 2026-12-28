"use client";

import Link from "next/link";
import { useState } from "react";
import { ActionForm, AuthHeading } from "@/components/auth-form";
import { Button } from "@/components/ui/button";
import { useFormAction } from "@/hooks/use-form-action";
import { useHashToken } from "@/hooks/use-hash-token";
import { api } from "@/services/api";

export default function VerifyEmail() {
  const token = useHashToken();
  const [done, setDone] = useState(false);
  // A button, not an automatic request: mail scanners that open links must not use the token up.
  const form = useFormAction(async () => {
    await api("/auth/verify-email", { json: { token }, auth: false });
    setDone(true);
  });

  if (done) {
    return (
      <>
        <AuthHeading title="Email confirmed">Your account is ready.</AuthHeading>
        <Button asChild>
          <Link href="/login">Sign in</Link>
        </Button>
      </>
    );
  }
  if (token === null) {
    return <AuthHeading title="Link incomplete">Open the full link from your confirmation email.</AuthHeading>;
  }
  return (
    <>
      <AuthHeading title="Confirm your email">One click and your account is ready.</AuthHeading>
      <ActionForm action={() => form.run()} pending={form.pending} error={form.error} submit="Confirm email address" />
    </>
  );
}

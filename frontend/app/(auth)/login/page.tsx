"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ActionForm, AuthHeading } from "@/components/auth-form";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import { Alert } from "@/components/ui/surface";
import { useFormAction } from "@/hooks/use-form-action";
import { useSession } from "@/hooks/use-session";
import { takeDestination } from "@/services/after-login";
import { api } from "@/services/api";
import type { LoginResult, Session } from "@/types/api";

export default function Login() {
  const router = useRouter();
  const { signIn } = useSession();
  const [ticket, setTicket] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [resent, setResent] = useState(false);

  const finish = async (session: Session) => {
    await signIn(session);
    router.replace(takeDestination());
  };
  const password = useFormAction(async (data: FormData) => {
    setEmail(String(data.get("email")));
    const result = await api<LoginResult>("/auth/login", { json: Object.fromEntries(data), auth: false });
    if (result.mfa_required) setTicket(result.ticket ?? null);
    else if (result.session) await finish(result.session);
  });
  const code = useFormAction(async (data: FormData) => {
    await finish(await api<Session>("/auth/login/mfa", { json: { ticket, code: data.get("code") }, auth: false }));
  });
  const resend = useFormAction(async () => {
    await api("/auth/resend-verification", { json: { email }, auth: false });
    setResent(true);
  });

  if (ticket) {
    return (
      <>
        <AuthHeading title="Enter your code">
          Use the 6-digit code from your authenticator app, or one of your recovery codes.
        </AuthHeading>
        <ActionForm
          key="code"
          action={code.run}
          pending={code.pending}
          error={code.error}
          submit="Continue"
          footer={
            <Button variant="ghost" onClick={() => setTicket(null)}>
              Start again
            </Button>
          }
        >
          <TextField label="Code" name="code" autoComplete="one-time-code" autoFocus error={code.fields.code} />
        </ActionForm>
      </>
    );
  }

  return (
    <>
      <AuthHeading title="Sign in">
        New here?{" "}
        <Link href="/register" className="font-medium text-link underline underline-offset-4">
          Create an account
        </Link>
      </AuthHeading>
      <ActionForm
        action={password.run}
        pending={password.pending}
        error={password.error}
        submit="Sign in"
        footer={
          <Link href="/forgot-password" className="text-sm text-link underline underline-offset-4">
            Forgot your password?
          </Link>
        }
      >
        {password.error?.code === "email_not_verified" &&
          (resent ? (
            <Alert tone="success">A new confirmation link is on its way to {email}.</Alert>
          ) : (
            <Button variant="secondary" size="sm" pending={resend.pending} onClick={() => resend.run()}>
              Send a new confirmation link
            </Button>
          ))}
        <TextField
          label="Email"
          name="email"
          type="email"
          autoComplete="username"
          defaultValue={email}
          error={password.fields.email}
        />
        <TextField
          label="Password"
          name="password"
          type="password"
          autoComplete="current-password"
          error={password.fields.password}
        />
      </ActionForm>
    </>
  );
}

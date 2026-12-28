"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ActionForm, AuthHeading } from "@/components/auth-form";
import { Button } from "@/components/ui/button";
import { Alert, Skeleton } from "@/components/ui/surface";
import { useFormAction } from "@/hooks/use-form-action";
import { useHashToken } from "@/hooks/use-hash-token";
import { useSession } from "@/hooks/use-session";
import { rememberDestination } from "@/services/after-login";
import { api } from "@/services/api";
import type { InvitationPreview } from "@/types/api";

export default function AcceptInvite() {
  const router = useRouter();
  const token = useHashToken();
  const { status, me, reload, signOut } = useSession();
  const preview = useQuery({
    queryKey: ["invitation", token],
    queryFn: () => api<InvitationPreview>("/invitations/preview", { json: { token }, auth: false }),
    enabled: !!token,
  });
  const accept = useFormAction(async () => {
    await api("/invitations/accept", { json: { token } });
    await reload();
    router.replace("/dashboard");
  });

  if (token === null) {
    return <AuthHeading title="Link incomplete">Open the full link from your invitation email.</AuthHeading>;
  }
  if (preview.isError) {
    return (
      <>
        <AuthHeading title="This invitation cannot be used" />
        <Alert tone="danger">{preview.error.message} Ask the person who invited you to send a new one.</Alert>
      </>
    );
  }
  if (!preview.data || status === "loading") {
    return (
      <div role="status" aria-label="Loading">
        <Skeleton className="h-28" />
      </div>
    );
  }
  const { organisation, email, role } = preview.data;
  const wrongAccount = me && me.email !== email;
  const remember = () => rememberDestination(`/accept-invite#token=${token}`);

  return (
    <>
      <AuthHeading title={`Join ${organisation}`}>
        You are invited as: {role}. The invitation is for {email}.
      </AuthHeading>
      {!me ? (
        <div className="space-y-4">
          <p>Sign in with that address to accept. If you are new, register first, then open this link again.</p>
          <div className="flex flex-wrap gap-3">
            <Button asChild>
              <Link href="/login" onClick={remember}>
                Sign in
              </Link>
            </Button>
            <Button asChild variant="secondary">
              <Link href="/register" onClick={remember}>
                Create account
              </Link>
            </Button>
          </div>
        </div>
      ) : wrongAccount ? (
        <div className="space-y-4">
          <Alert tone="warning">You are signed in as {me.email}.</Alert>
          <Button variant="secondary" onClick={() => signOut()}>
            Sign out and switch account
          </Button>
        </div>
      ) : (
        <ActionForm action={() => accept.run()} pending={accept.pending} error={accept.error} submit="Accept invitation" />
      )}
    </>
  );
}

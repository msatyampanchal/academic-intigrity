"use client";

import { useQueryClient } from "@tanstack/react-query";
import { createContext, use, useCallback, useEffect, useMemo, useState } from "react";
import { api, refreshSession, setAccessToken, setOrganisation, setSignedOutHandler } from "@/services/api";
import type { Me, Membership, Session } from "@/types/api";

type Status = "loading" | "anonymous" | "authenticated" | "error";

type SessionValue = {
  status: Status;
  me: Me | null;
  membership: Membership | null;
  can: (permission: string) => boolean;
  canPlatform: (permission: string) => boolean;
  signIn: (session: Session) => Promise<void>;
  signOut: () => Promise<void>;
  reload: () => Promise<void>;
  switchOrganisation: (id: string) => void;
};

const SessionContext = createContext<SessionValue | null>(null);
const ORG_KEY = "active-organisation";

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<Status>("loading");
  const [me, setMe] = useState<Me | null>(null);
  const [orgId, setOrgId] = useState<string | null>(null);

  const reload = useCallback(async () => {
    const next = await api<Me>("/me");
    const saved = localStorage.getItem(ORG_KEY);
    const active = next.memberships.find((m) => m.organisation_id === saved) ?? next.memberships[0];
    setOrganisation(active?.organisation_id ?? null);
    setOrgId(active?.organisation_id ?? null);
    setMe(next);
    setStatus("authenticated");
  }, []);

  const clear = useCallback(() => {
    setAccessToken(null);
    setOrganisation(null);
    queryClient.clear();
    setMe(null);
    setStatus("anonymous");
  }, [queryClient]);

  useEffect(() => {
    setSignedOutHandler(clear);
    refreshSession()
      .then((ok) => (ok ? reload() : setStatus("anonymous")))
      .catch(() => setStatus("error"));
  }, [clear, reload]);

  const value = useMemo<SessionValue>(() => {
    const membership = me?.memberships.find((m) => m.organisation_id === orgId) ?? null;
    return {
      status,
      me,
      membership,
      can: (p) => membership?.permissions.includes(p) ?? false,
      canPlatform: (p) => me?.platform_permissions.includes(p) ?? false,
      signIn: async (session) => {
        setAccessToken(session.access_token);
        await reload();
      },
      signOut: async () => {
        await api("/auth/logout", { method: "POST", auth: false }).catch(() => {});
        localStorage.removeItem(ORG_KEY);
        clear();
      },
      reload,
      switchOrganisation: (id) => {
        localStorage.setItem(ORG_KEY, id);
        setOrganisation(id);
        queryClient.clear(); // never show one organisation's data while in another
        setOrgId(id);
      },
    };
  }, [status, me, orgId, reload, clear, queryClient]);

  return <SessionContext value={value}>{children}</SessionContext>;
}

export function useSession() {
  const value = use(SessionContext);
  if (!value) throw new Error("useSession must be used inside SessionProvider");
  return value;
}

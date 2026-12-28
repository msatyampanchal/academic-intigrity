"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Tabs } from "radix-ui";
import { Suspense } from "react";
import { PrivacySettings } from "@/components/app/settings/privacy";
import { ProfileSettings } from "@/components/app/settings/profile";
import { SecuritySettings } from "@/components/app/settings/security";
import { PageHeader } from "@/components/ui/surface";

const tabs = [
  ["profile", "Profile", ProfileSettings],
  ["security", "Security", SecuritySettings],
  ["privacy", "Privacy", PrivacySettings],
] as const;

export default function SettingsPage() {
  return (
    <Suspense>
      <Settings />
    </Suspense>
  );
}

function Settings() {
  const router = useRouter();
  const requested = useSearchParams().get("tab");
  const active = tabs.some(([key]) => key === requested) ? requested! : "profile";
  return (
    <>
      <PageHeader title="Settings" />
      <Tabs.Root value={active} onValueChange={(tab) => router.replace(`/settings?tab=${tab}`)}>
        <Tabs.List className="mb-6 flex gap-6 border-b" aria-label="Settings">
          {tabs.map(([key, label]) => (
            <Tabs.Trigger
              key={key}
              value={key}
              className="-mb-px border-b-2 border-transparent py-2.5 text-sm text-ink-2 data-[state=active]:border-primary data-[state=active]:font-medium data-[state=active]:text-ink"
            >
              {label}
            </Tabs.Trigger>
          ))}
        </Tabs.List>
        {tabs.map(([key, , Panel]) => (
          <Tabs.Content key={key} value={key} className="max-w-3xl space-y-6">
            <Panel />
          </Tabs.Content>
        ))}
      </Tabs.Root>
    </>
  );
}

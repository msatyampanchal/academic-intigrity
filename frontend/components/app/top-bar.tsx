"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Check, ChevronDown, LogOut, Moon, Search, Settings, Sun } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { DropdownMenu as Menu, Popover } from "radix-ui";
import { useSyncExternalStore } from "react";
import { Button } from "@/components/ui/button";
import { useSession } from "@/hooks/use-session";
import { api } from "@/services/api";
import { cn, formatDateTime } from "@/services/utils";
import type { Notifications } from "@/types/api";

const panel = "z-50 rounded-lg border bg-surface p-1 shadow-xl";
const item =
  "flex items-center gap-2.5 rounded px-3 py-2 text-sm outline-none data-[highlighted]:bg-sunken [&_svg]:size-4";

export function TopBar({ menu }: { menu: React.ReactNode }) {
  const router = useRouter();
  const { can } = useSession();
  const canSearch = ["manuscripts:read_own", "manuscripts:read_all", "manuscripts:read_assigned"].some(can);
  return (
    <header className="sticky top-0 z-30 flex h-16 items-center gap-2 border-b bg-surface px-4 sm:px-8">
      {menu}
      <OrganisationSwitcher />
      {canSearch && (
        <form
          role="search"
          className="relative ml-auto hidden w-72 md:block"
          onSubmit={(e) => {
            e.preventDefault();
            const q = String(new FormData(e.currentTarget).get("q")).trim();
            router.push(q ? `/manuscripts?q=${encodeURIComponent(q)}` : "/manuscripts");
          }}
        >
          <Search className="pointer-events-none absolute top-2.5 left-3 size-4 text-ink-2" aria-hidden />
          <input
            name="q"
            type="search"
            aria-label="Search manuscripts by title"
            placeholder="Search manuscripts"
            className="h-9 w-full rounded-md border border-control bg-surface pr-3 pl-9 text-sm placeholder:text-ink-2"
          />
        </form>
      )}
      <div className={cn("flex items-center gap-1", canSearch ? "ml-auto md:ml-2" : "ml-auto")}>
        <ThemeToggle />
        <NotificationCentre />
        <UserMenu />
      </div>
    </header>
  );
}

function OrganisationSwitcher() {
  const { me, membership, switchOrganisation } = useSession();
  if (!me || !membership) return null;
  if (me.memberships.length === 1) {
    return <span className="truncate text-sm font-medium">{membership.name}</span>;
  }
  return (
    <Menu.Root>
      <Menu.Trigger asChild>
        <Button variant="ghost" className="max-w-[45vw] min-w-0 shrink px-2">
          <span className="truncate">{membership.name}</span>
          <ChevronDown aria-hidden />
          <span className="sr-only">, switch organisation</span>
        </Button>
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content align="start" className={cn(panel, "max-w-[90vw] min-w-60")}>
          {me.memberships.map((m) => (
            <Menu.Item key={m.organisation_id} className={item} onSelect={() => switchOrganisation(m.organisation_id)}>
              <Check className={cn(m !== membership && "invisible")} aria-label={m === membership ? "Current" : undefined} />
              <span className="truncate">{m.name}</span>
            </Menu.Item>
          ))}
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}

const watchTheme = (notify: () => void) => {
  const observer = new MutationObserver(notify);
  observer.observe(document.documentElement, { attributeFilter: ["class"] });
  return () => observer.disconnect();
};

function ThemeToggle() {
  const dark = useSyncExternalStore(watchTheme, () => document.documentElement.classList.contains("dark"), () => false);
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label={dark ? "Use light mode" : "Use dark mode"}
      onClick={() => {
        document.documentElement.classList.toggle("dark", !dark);
        localStorage.setItem("theme", dark ? "light" : "dark");
      }}
    >
      {dark ? <Sun aria-hidden /> : <Moon aria-hidden />}
    </Button>
  );
}

function NotificationCentre() {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api<Notifications>("/me/notifications"),
    refetchInterval: 60_000,
  });
  const read = useMutation({
    mutationFn: () => api("/me/notifications/read", { method: "POST" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["notifications"] }),
  });
  const unread = query.data?.unread ?? 0;
  return (
    <Popover.Root onOpenChange={(open) => !open && unread > 0 && read.mutate()}>
      <Popover.Trigger asChild>
        <Button variant="ghost" size="icon" className="relative" aria-label={`Notifications, ${unread} unread`}>
          <Bell aria-hidden />
          {unread > 0 && (
            <span className="absolute top-1 right-1 grid min-w-4 place-items-center rounded-full bg-danger px-1 text-[0.625rem] leading-4 font-semibold text-white">
              {unread > 9 ? "9+" : unread}
            </span>
          )}
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" aria-label="Notifications" className={cn(panel, "w-80 max-w-[90vw] p-0")}>
          <h2 className="border-b px-4 py-3 text-sm font-semibold">Notifications</h2>
          {query.isError && <p className="px-4 py-6 text-sm text-red">Notifications could not be loaded.</p>}
          {query.data?.items.length === 0 && <p className="px-4 py-6 text-sm text-ink-2">Nothing new.</p>}
          <ul className="max-h-96 divide-y overflow-y-auto">
            {query.data?.items.map((n) => (
              <li key={n.id} className="px-4 py-3 text-sm">
                <p className={cn(!n.read_at && "font-semibold")}>
                  {n.link ? (
                    <Link href={n.link} className="hover:underline">
                      {n.title}
                    </Link>
                  ) : (
                    n.title
                  )}
                </p>
                {n.body && <p className="mt-0.5 text-ink-2">{n.body}</p>}
                <p className="mt-1 text-xs text-ink-2">{formatDateTime(n.created_at)}</p>
              </li>
            ))}
          </ul>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function UserMenu() {
  const { me, signOut } = useSession();
  if (!me) return null;
  const initials = me.full_name
    .split(/\s+/)
    .map((w) => w[0])
    .filter((_, i, all) => i === 0 || i === all.length - 1)
    .join("")
    .toUpperCase();
  return (
    <Menu.Root>
      <Menu.Trigger asChild>
        <button
          type="button"
          aria-label="Your account"
          className="ml-1 grid size-9 place-items-center rounded-full bg-blue-wash text-xs font-semibold text-link"
        >
          {initials}
        </button>
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content align="end" className={cn(panel, "min-w-60")}>
          <div className="border-b px-3 py-2.5">
            <p className="text-sm font-semibold">{me.full_name}</p>
            <p className="truncate text-[0.8125rem] text-ink-2">{me.email}</p>
          </div>
          <div className="pt-1">
            <Menu.Item asChild className={item}>
              <Link href="/settings">
                <Settings aria-hidden /> Settings
              </Link>
            </Menu.Item>
            <Menu.Item className={item} onSelect={() => void signOut()}>
              <LogOut aria-hidden /> Sign out
            </Menu.Item>
          </div>
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}

"use client";

import { ChevronsLeft, ChevronsRight, Menu } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Dialog } from "radix-ui";
import { useEffect, useState } from "react";
import { Logo, Mark } from "@/components/logo";
import { Button } from "@/components/ui/button";
import { Alert, Skeleton } from "@/components/ui/surface";
import { useSession } from "@/hooks/use-session";
import { rememberDestination } from "@/services/after-login";
import { cn } from "@/services/utils";
import { adminNav, mainNav, type NavItem } from "./nav";
import { TopBar } from "./top-bar";

export function Shell({ children }: { children: React.ReactNode }) {
  const { status, membership } = useSession();
  const router = useRouter();
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [drawer, setDrawer] = useState(false);

  useEffect(() => {
    if (status !== "anonymous") return;
    rememberDestination(pathname);
    router.replace("/login");
  }, [status, pathname, router]);

  if (status === "error") {
    return (
      <main id="main" className="mx-auto max-w-lg px-6 py-24">
        <Alert tone="danger" title="The service is unavailable right now">
          <p>You are still signed in. Try again in a moment.</p>
          <Button variant="secondary" size="sm" className="mt-3" onClick={() => window.location.reload()}>
            Try again
          </Button>
        </Alert>
      </main>
    );
  }
  if (status !== "authenticated") {
    return (
      <main id="main" className="mx-auto max-w-4xl space-y-4 px-6 py-24" role="status" aria-label="Loading">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-48" />
      </main>
    );
  }

  return (
    <div className="flex min-h-dvh">
      <aside
        className={cn(
          "sticky top-0 hidden h-dvh shrink-0 flex-col bg-navy text-white transition-[width] lg:flex",
          collapsed ? "w-16" : "w-60",
        )}
      >
        <Link href="/dashboard" className="flex h-16 items-center px-5" aria-label="Dashboard">
          {collapsed ? <Mark /> : <Logo className="text-[0.9375rem]" />}
        </Link>
        <NavList collapsed={collapsed} />
        <button
          type="button"
          onClick={() => setCollapsed(!collapsed)}
          aria-expanded={!collapsed}
          className="mt-auto flex h-12 items-center gap-3 border-t border-white/15 px-5 text-sm text-white/80 hover:bg-white/10"
        >
          {collapsed ? <ChevronsRight className="size-5" aria-hidden /> : <ChevronsLeft className="size-5" aria-hidden />}
          <span className={cn(collapsed && "sr-only")}>{collapsed ? "Expand menu" : "Collapse menu"}</span>
        </button>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          menu={
            <Dialog.Root open={drawer} onOpenChange={setDrawer}>
              <Dialog.Trigger asChild>
                <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Open menu">
                  <Menu className="size-5" aria-hidden />
                </Button>
              </Dialog.Trigger>
              <Dialog.Portal>
                <Dialog.Overlay className="fixed inset-0 z-40 bg-black/50" />
                <Dialog.Content
                  aria-describedby=""
                  className="fixed inset-y-0 left-0 z-50 w-72 max-w-[85vw] bg-navy pt-5 text-white"
                >
                  <Dialog.Title className="px-5 pb-4">
                    <Logo />
                  </Dialog.Title>
                  <NavList onNavigate={() => setDrawer(false)} />
                </Dialog.Content>
              </Dialog.Portal>
            </Dialog.Root>
          }
        />
        {/* Remounting on an organisation switch discards state that belonged to the previous one. */}
        <main id="main" key={membership?.organisation_id} className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}

function NavList({ collapsed, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  const { can, canPlatform } = useSession();
  const pathname = usePathname();
  const admin = adminNav.filter((i) => i.platform && canPlatform(i.platform));

  const link = ({ href, label, icon: Icon }: NavItem) => {
    const active = pathname === href || pathname.startsWith(`${href}/`);
    return (
      <li key={href}>
        <Link
          href={href}
          onClick={onNavigate}
          title={collapsed ? label : undefined}
          aria-current={active ? "page" : undefined}
          className={cn(
            "flex h-10 items-center gap-3 rounded-md px-3 text-sm outline-offset-[-2px] focus-visible:outline-white",
            active ? "bg-white/15 font-medium" : "text-white/80 hover:bg-white/10 hover:text-white",
          )}
        >
          <Icon className="size-[1.125rem] shrink-0" aria-hidden />
          <span className={cn(collapsed && "sr-only")}>{label}</span>
        </Link>
      </li>
    );
  };

  return (
    <nav aria-label="Main" className="overflow-y-auto px-2 pt-2 pb-4">
      <ul className="space-y-1">{mainNav.filter((i) => !i.anyOf || i.anyOf.some(can)).map(link)}</ul>
      {admin.length > 0 && (
        <>
          <p className={cn("px-3 pt-6 pb-2 text-xs text-white/75", collapsed && "sr-only")}>Platform administration</p>
          <ul className="space-y-1">{admin.map(link)}</ul>
        </>
      )}
    </nav>
  );
}

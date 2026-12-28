import Link from "next/link";
import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";
import { PLATFORM_NAME } from "@/services/utils";

const policies = [
  ["/academic-integrity-policy", "Academic integrity policy"],
  ["/privacy", "Privacy"],
  ["/terms", "Terms"],
  ["/data-retention", "Data retention"],
] as const;

export default function PublicLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b bg-surface">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-3 px-6 py-3.5">
          <Link href="/">
            <Logo />
          </Link>
          <nav aria-label="Main" className="flex flex-wrap items-center gap-2 text-sm">
            <Link href="/how-it-works" className="px-3 py-2 hover:underline">
              How it works
            </Link>
            <Button asChild variant="ghost">
              <Link href="/login">Sign in</Link>
            </Button>
            <Button asChild className="hidden sm:inline-flex">
              <Link href="/register">Create account</Link>
            </Button>
          </nav>
        </div>
      </header>
      <main id="main" className="flex-1">
        {children}
      </main>
      <footer className="border-t bg-surface">
        <div className="mx-auto flex max-w-6xl flex-wrap items-baseline justify-between gap-4 px-6 py-8 text-sm text-ink-2">
          <p>{PLATFORM_NAME}</p>
          <nav aria-label="Policies" className="flex flex-wrap gap-x-6 gap-y-2">
            {policies.map(([href, label]) => (
              <Link key={href} href={href} className="hover:underline">
                {label}
              </Link>
            ))}
          </nav>
        </div>
      </footer>
    </div>
  );
}

import Link from "next/link";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <main id="main" className="mx-auto max-w-prose px-6 py-24">
      <h1 className="font-serif text-3xl font-semibold">Page not found</h1>
      <p className="mt-3 mb-6 text-ink-2">The address may be mistyped, or the page may have moved.</p>
      <Button asChild>
        <Link href="/">Go to the home page</Link>
      </Button>
    </main>
  );
}

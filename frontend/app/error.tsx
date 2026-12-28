"use client";

import { Button } from "@/components/ui/button";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <main id="main" className="mx-auto max-w-prose px-6 py-24">
      <h1 className="font-serif text-3xl font-semibold">This page stopped working</h1>
      <p className="mt-3 mb-6 text-ink-2">Your manuscripts are not affected. Try loading the page again.</p>
      <Button onClick={reset}>Try again</Button>
    </main>
  );
}

"use client";

import { useEffect, useState } from "react";

/** Reports the query once typing pauses. */
export function SearchBox({ label, onChange }: { label: string; onChange: (value: string) => void }) {
  const [value, setValue] = useState<string | null>(null);
  useEffect(() => {
    if (value === null) return;
    const timer = setTimeout(() => onChange(value.trim()), 250);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- callers pass inline functions
  }, [value]);
  return (
    <input
      type="search"
      aria-label={label}
      placeholder={label}
      value={value ?? ""}
      onChange={(e) => setValue(e.target.value)}
      className="h-9 w-56 rounded-md border border-control bg-surface px-3 text-sm placeholder:text-ink-2"
    />
  );
}

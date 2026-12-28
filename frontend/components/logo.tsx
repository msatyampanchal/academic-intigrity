import { cn, PLATFORM_NAME } from "@/services/utils";

/** A page with an annotated margin: the product's idea in one mark. */
export function Mark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={cn("size-6", className)} aria-hidden fill="none">
      <rect x="3" y="2" width="18" height="20" rx="2.5" stroke="currentColor" strokeWidth="1.8" />
      <path d="M8.5 2v20" stroke="currentColor" strokeWidth="1.2" opacity=".55" />
      <path d="M11.5 8h6M11.5 16h6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      <path d="M11.5 12h6" stroke="#2dd4bf" strokeWidth="2.4" strokeLinecap="round" />
      <circle cx="5.8" cy="12" r="1.2" fill="#2dd4bf" />
    </svg>
  );
}

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("flex items-center gap-2.5 font-serif text-[1.0625rem] leading-tight font-semibold", className)}>
      <Mark className="shrink-0" />
      {PLATFORM_NAME}
    </span>
  );
}

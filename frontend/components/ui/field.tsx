"use client";

import { useId } from "react";
import { cn } from "@/services/utils";

const control =
  "w-full rounded-md border border-control bg-surface px-3 text-ink placeholder:text-ink-2 aria-invalid:border-danger";

type Common = { label: string; hint?: React.ReactNode; error?: string };

function Wrapper({ id, label, hint, error, children }: Common & { id: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      {children}
      {error ? (
        <p id={`${id}-note`} className="text-[0.8125rem] text-red">
          {error}
        </p>
      ) : (
        hint && (
          <p id={`${id}-note`} className="text-[0.8125rem] text-ink-2">
            {hint}
          </p>
        )
      )}
    </div>
  );
}

const aria = (id: string, { hint, error }: Common) => ({
  id,
  "aria-invalid": error ? true : undefined,
  "aria-describedby": error || hint ? `${id}-note` : undefined,
});

export function TextField({ label, hint, error, className, ...props }: Common & React.ComponentProps<"input">) {
  const id = useId();
  const common = { label, hint, error };
  return (
    <Wrapper id={id} {...common}>
      <input className={cn(control, "h-10", className)} {...aria(id, common)} {...props} />
    </Wrapper>
  );
}

export function TextArea({ label, hint, error, className, ...props }: Common & React.ComponentProps<"textarea">) {
  const id = useId();
  const common = { label, hint, error };
  return (
    <Wrapper id={id} {...common}>
      <textarea className={cn(control, "min-h-24 py-2", className)} {...aria(id, common)} {...props} />
    </Wrapper>
  );
}

export function SelectField({ label, hint, error, className, ...props }: Common & React.ComponentProps<"select">) {
  const id = useId();
  const common = { label, hint, error };
  return (
    <Wrapper id={id} {...common}>
      <select className={cn(control, "h-10", className)} {...aria(id, common)} {...props} />
    </Wrapper>
  );
}

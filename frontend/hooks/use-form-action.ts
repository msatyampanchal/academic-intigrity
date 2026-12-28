"use client";

import { useState } from "react";
import { ApiError, type FieldErrors } from "@/services/api";

/** Pending, error and field-error state around one async submit. */
export function useFormAction<A extends unknown[]>(action: (...args: A) => Promise<void>) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function run(...args: A) {
    setPending(true);
    setError(null);
    try {
      await action(...args);
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "unexpected", "Something went wrong. Try again."));
    } finally {
      setPending(false);
    }
  }

  const fields: FieldErrors = error?.fields ?? {};
  return { run, pending, error, fields, reset: () => setError(null) };
}

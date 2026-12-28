import type { ApiError } from "@/services/api";
import { Alert } from "./ui/surface";
import { Button } from "./ui/button";

export function AuthHeading({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <header className="mb-6">
      <h1 className="font-serif text-3xl font-semibold">{title}</h1>
      {children && <p className="mt-2 text-ink-2">{children}</p>}
    </header>
  );
}

/** A form with its submit button and error message. `action` receives the submitted values. */
export function ActionForm({ action, pending, error, submit, children, footer }: {
  action: (data: FormData) => void;
  pending: boolean;
  error: ApiError | null;
  submit: string;
  children?: React.ReactNode;
  footer?: React.ReactNode;
}) {
  return (
    <form
      noValidate
      className="space-y-5"
      onSubmit={(event) => {
        event.preventDefault(); // keeps what was typed, unlike a React form action
        action(new FormData(event.currentTarget));
      }}
    >
      {error && error.code !== "validation_error" && <Alert tone="danger">{error.message}</Alert>}
      {children}
      <div className="flex flex-wrap items-center gap-4">
        <Button type="submit" pending={pending}>
          {submit}
        </Button>
        {footer}
      </div>
    </form>
  );
}

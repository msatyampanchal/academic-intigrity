import { Alert } from "@/components/ui/surface";

export function Prose({ title, draft, children }: { title: string; draft?: boolean; children: React.ReactNode }) {
  return (
    <article className="mx-auto max-w-[44rem] px-6 py-14 [&_h2]:mt-10 [&_h2]:font-serif [&_h2]:text-xl [&_h2]:font-semibold [&_li]:mt-1.5 [&_ol]:mt-3 [&_ol]:list-decimal [&_ol]:pl-5 [&_p]:mt-3 [&_ul]:mt-3 [&_ul]:list-disc [&_ul]:pl-5">
      <h1 className="mb-6 font-serif text-4xl font-semibold">{title}</h1>
      {draft && (
        <Alert tone="warning" title="Draft for legal review">
          This text describes how the software behaves. It must be reviewed by a lawyer, and completed with the
          operator’s legal identity and contact details, before the service opens to the public.
        </Alert>
      )}
      {children}
    </article>
  );
}

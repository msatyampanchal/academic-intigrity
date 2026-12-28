"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { UploadForm } from "@/components/app/upload-form";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import { Card, PageHeader } from "@/components/ui/surface";
import { useSession } from "@/hooks/use-session";

export default function NewManuscript() {
  const router = useRouter();
  const { membership } = useSession();
  const personal = membership?.kind === "personal";
  return (
    <>
      <PageHeader
        title="Add manuscript"
        description={
          personal
            ? "Stored in your personal workspace. Only you can open it."
            : `Stored in ${membership?.name}. Its journal editors can open it, and so can reviewers it is assigned to.`
        }
      />
      <Card className="max-w-2xl p-6">
        <UploadForm
          path="/manuscripts"
          submit="Add manuscript"
          onDone={(m) => router.push(`/manuscripts/${m.id}`)}
          cancel={
            <Button asChild variant="ghost">
              <Link href="/manuscripts">Cancel</Link>
            </Button>
          }
        >
          {(fields) => (
            <>
              <TextField label="Title" name="title" maxLength={500} error={fields.title} />
              <TextField
                label="Discipline (optional)"
                name="discipline"
                maxLength={120}
                hint="For example: Marine ecology"
                error={fields.discipline}
              />
            </>
          )}
        </UploadForm>
      </Card>
      <p className="mt-4 max-w-2xl text-sm text-ink-2">
        The file is not shared, indexed or sent to an outside service. You can change this under{" "}
        <Link href="/settings?tab=privacy" className="text-link underline underline-offset-4">
          privacy settings
        </Link>
        .
      </p>
    </>
  );
}

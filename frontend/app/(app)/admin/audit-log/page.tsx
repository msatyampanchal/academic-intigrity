import { AuditTable } from "@/components/app/audit-table";
import { PageHeader } from "@/components/ui/surface";

export default function AdminAuditLog() {
  return (
    <>
      <PageHeader title="Platform audit log" />
      <AuditTable path="/admin/audit-log" description="Actions across every organisation, without manuscript titles or content." />
    </>
  );
}

import type { Metadata } from "next";
import { Prose } from "@/components/prose";

export const metadata: Metadata = { title: "Data retention policy" };

export default function DataRetention() {
  return (
    <Prose title="Data retention policy" draft>
      <h2>Manuscripts</h2>
      <p>
        Kept until you delete them, unless the workspace sets a retention period of 1 to 3,650 days. The period restarts
        when a new version is added. When it ends, the manuscript is deleted and its owner is notified. The manuscript’s
        page shows its deletion date.
      </p>
      <h2>Accounts and sessions</h2>
      <p>
        Sessions end after 14 days without use. Expired sessions and emailed links are erased 30 days after they expire.
      </p>
      <h2>Audit records</h2>
      <p>
        Security and access records are append-only and contain no manuscript titles or text. [Retention period to be set
        by the operator.]
      </p>
      <h2>Backups</h2>
      <p>
        Deleted files can remain in encrypted backups until those backups expire. The recommended schedule is 35 days.
        [The operator must confirm the schedule in use.]
      </p>
    </Prose>
  );
}

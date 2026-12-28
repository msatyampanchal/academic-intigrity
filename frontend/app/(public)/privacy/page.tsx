import type { Metadata } from "next";
import { Prose } from "@/components/prose";

export const metadata: Metadata = { title: "Privacy policy" };

export default function Privacy() {
  return (
    <Prose title="Privacy policy" draft>
      <h2>What is stored</h2>
      <ul>
        <li>Account details: name, email, affiliation, ORCID iD if you add one, and a one-way hash of your password.</li>
        <li>Manuscripts: the files you upload, their titles, and technical details such as size and page count.</li>
        <li>Security records: sign-ins, IP addresses, devices, and actions taken on manuscripts and memberships.</li>
        <li>Your consent choices, with the date and policy version for each.</li>
      </ul>
      <h2>What is never done without your permission</h2>
      <p>Three uses are off by default. You can turn each on or off under Settings, Privacy:</p>
      <ul>
        <li>Sending manuscript text to an external analysis provider.</li>
        <li>Adding a manuscript to a comparison index shared with other users.</li>
        <li>Using a manuscript to train or evaluate models.</li>
      </ul>
      <h2>Who can see a manuscript</h2>
      <p>
        You, plus people whose role in the organisation you upload to allows it. Institutional administrators and platform
        staff cannot open manuscripts through the application.
      </p>
      <h2>Deletion</h2>
      <p>
        Deleting a manuscript removes its title and file names at once and destroys its encrypted files, normally within
        minutes. A record that a manuscript was deleted, without its title or content, stays in the audit log. Copies in
        encrypted backups expire on the backup schedule described under data retention.
      </p>
      <h2>Your rights</h2>
      <p>
        You can see and correct your account details, withdraw consent, and delete your manuscripts yourself. To close
        your account or get a copy of your data, contact the operator. [Operator name, address and grievance or data
        protection officer to be added.]
      </p>
    </Prose>
  );
}

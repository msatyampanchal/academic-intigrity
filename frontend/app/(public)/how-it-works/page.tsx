import type { Metadata } from "next";
import { Prose } from "@/components/prose";

export const metadata: Metadata = { title: "How it works" };

export default function HowItWorks() {
  return (
    <Prose title="How it works">
      <h2>1. Add a manuscript</h2>
      <p>
        Upload a PDF, DOCX, ODT, RTF, LaTeX or text file, or paste text. The file is checked, encrypted and stored in your
        private workspace. Damaged and password-protected files, and documents containing macros, are refused with an
        explanation.
      </p>
      <h2>2. Keep its history</h2>
      <p>
        Each new draft becomes a numbered version. Earlier versions never change, so you can always return to the file you
        submitted.
      </p>
      <h2>3. Decide who can see it</h2>
      <p>
        In your personal workspace, only you can. In an organisation, access follows roles: reviewers see manuscripts
        they have accepted, editors see their journal’s submissions, and institutional administrators see usage totals but
        no manuscript titles or files.
      </p>
      <h2>4. Analyse it (in development)</h2>
      <p>
        Similarity, AI-writing indicators, citations, integrity and writing quality will run as separate analyses. They
        will be reported separately, too: there will be no combined “misconduct score”, because these measures answer
        different questions. A result will always name the method, its version, what was searched and what it cannot tell
        you.
      </p>
      <h2>What the platform will not do</h2>
      <ul>
        <li>State that someone plagiarised, or that a text was written by AI.</li>
        <li>Show a score when the evidence does not support one.</li>
        <li>Help disguise AI-written text or avoid detection.</li>
      </ul>
    </Prose>
  );
}

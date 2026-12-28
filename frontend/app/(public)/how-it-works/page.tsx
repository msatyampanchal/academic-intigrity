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
      <h2>4. Check its wording against published sources</h2>
      <p>
        A similarity check finds wording that is identical or lightly edited in the source library, and shows each passage
        beside its source. The library holds openly licensed articles from PubMed Central. Websites, subscription journals
        and student papers are not searched, and translated text usually is not found, so a low figure does not show that a
        text is original.
      </p>
      <p>
        The check also lists passages that may restate a source in other words. A language model on our own servers finds
        them. It misses some and flags some unrelated text, so they never count towards the percentage.
      </p>
      <p>
        The percentage is the number of distinct words found in a source, divided by the words compared. You can leave out
        references, quotations, cited passages, common phrases or chosen sources, and the figure is worked out again. No
        percentage is given when the text is too short or there is nothing to compare with. Scanned pages in English are read by
        text recognition, which makes mistakes, so their figure can be too low.
      </p>
      <h2>5. Issue a report</h2>
      <p>
        A PDF report records the figure, what was left out, the passages beside their sources and the limits of the check.
        It carries a code that anyone can use to confirm it is genuine, without seeing the manuscript, author or result.
      </p>
      <h2>What comes next</h2>
      <p>
        AI-writing indicators, citations, integrity and writing quality will run as separate analyses and be reported
        separately. There will be no combined “misconduct score”, because these measures answer different questions.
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

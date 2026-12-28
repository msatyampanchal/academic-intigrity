import type { Metadata } from "next";
import { Prose } from "@/components/prose";

export const metadata: Metadata = { title: "Academic integrity policy" };

export default function IntegrityPolicy() {
  return (
    <Prose title="Academic integrity policy" draft>
      <h2>Decision support, not judgement</h2>
      <p>
        The platform gathers evidence for people to assess. No result is a finding of misconduct, and none should be the
        sole basis for a decision about a person.
      </p>
      <h2>Similarity is not plagiarism</h2>
      <p>
        Matching text can be quoted, cited, standard terminology, the author’s own earlier work or coincidence. Similarity
        in meaning alone is never presented as evidence of plagiarism.
      </p>
      <h2>AI-writing indicators are probabilistic</h2>
      <p>
        Detectors make mistakes in both directions. Writing by non-native English speakers, translated or professionally
        edited text, formulaic scientific prose and short documents carry a higher risk of false positives. Indicators
        always need human assessment, and the author should have a chance to respond.
      </p>
      <h2>What we ask of institutions and journals</h2>
      <ul>
        <li>Tell authors when their manuscripts are analysed, and share the evidence with them.</li>
        <li>Read the matched passages, not only the percentage.</li>
        <li>Follow your own fair process before drawing any conclusion.</li>
      </ul>
      <h2>Prohibited use</h2>
      <p>
        You may not upload work you have no right to upload, breach the confidentiality of peer review, or use the
        platform to disguise the origin of a text.
      </p>
    </Prose>
  );
}

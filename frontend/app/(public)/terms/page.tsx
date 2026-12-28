import type { Metadata } from "next";
import { Prose } from "@/components/prose";

export const metadata: Metadata = { title: "Terms of service" };

export default function Terms() {
  return (
    <Prose title="Terms of service" draft>
      <h2>Your manuscripts remain yours</h2>
      <p>
        You keep all rights in what you upload. You allow the platform to store and process it only to provide the
        features you use.
      </p>
      <h2>Your responsibilities</h2>
      <ul>
        <li>Upload only work you have the right to upload.</li>
        <li>Keep your sign-in details to yourself, and keep manuscripts you review confidential.</li>
        <li>Do not present an analysis as proof of misconduct.</li>
      </ul>
      <h2>Results</h2>
      <p>
        Analyses are evidence to consider. They can be incomplete or wrong, and each states its limits. Decisions about
        people and publications are yours.
      </p>
      <h2>Availability and liability</h2>
      <p>[To be completed by the operator’s lawyers, including governing law, fees, refunds and liability.]</p>
    </Prose>
  );
}

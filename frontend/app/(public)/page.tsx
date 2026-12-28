import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/surface";

const modules = [
  ["Similarity analysis", "Matched passages beside their sources, with a note of any citation nearby and what was searched. Possible paraphrases are listed separately and never counted.", "Available"],
  ["AI-writing indicators", "Probabilistic signals with model version and error rates, or “inconclusive” when the evidence is thin.", "Planned"],
  ["Citation verification", "References checked against scholarly registries, including retractions.", "Planned"],
  ["Integrity and writing review", "Missing declarations, inconsistent numbers and unclear passages, each tied to a location.", "Planned"],
  ["Peer-review workspace", "Confidential assignments and annotations. A person makes every recommendation.", "Planned"],
] as const;

const audiences = [
  ["Researchers", "Keep every draft of a manuscript in one private place and control exactly how long it is kept."],
  ["Reviewers and editors", "Work from role-based access: reviewers see only what they have accepted, editors see their journal."],
  ["Institutions", "Manage members, departments and retention without gaining access to anyone’s unpublished work."],
] as const;

export default function Home() {
  return (
    <>
      <section className="border-b">
        <div className="mx-auto grid max-w-6xl items-center gap-x-16 gap-y-12 px-6 py-16 lg:grid-cols-[1.05fr_1fr] lg:py-24">
          <div>
            <h1 className="font-serif text-[2.6rem] leading-[1.08] font-semibold sm:text-[3.4rem]">
              Evidence about a manuscript, not a verdict on its author
            </h1>
            <p className="mt-6 max-w-[34rem] text-lg text-ink-2">
              A confidential workspace for research manuscripts. Every observation points to a passage and a source, and
              the judgement stays with you.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button asChild>
                <Link href="/register">Create account</Link>
              </Button>
              <Button asChild variant="secondary">
                <Link href="/how-it-works">How it works</Link>
              </Button>
            </div>
          </div>
          <Specimen />
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-6 py-16">
        <h2 className="font-serif text-3xl font-semibold">Who it is for</h2>
        <div className="mt-8 grid gap-x-12 gap-y-8 md:grid-cols-3">
          {audiences.map(([title, body]) => (
            <div key={title} className="border-t-2 border-t-ink pt-4">
              <h3 className="font-semibold">{title}</h3>
              <p className="mt-2 text-ink-2">{body}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="border-y bg-surface">
        <div className="mx-auto grid max-w-6xl gap-x-16 gap-y-8 px-6 py-16 lg:grid-cols-[1fr_1.7fr]">
          <div>
            <h2 className="font-serif text-3xl font-semibold">What works today, and what is coming</h2>
            <p className="mt-4 text-ink-2">
              Similarity checks with PDF reports, private manuscript storage, version history, organisations, roles, retention rules and audit logs are
              available now. Other analyses are released one engine at a time, each after it has been tested.
            </p>
          </div>
          <dl className="divide-y border-y">
            {modules.map(([name, body, state]) => (
              <div key={name} className="grid gap-x-6 gap-y-1 py-4 sm:grid-cols-[12rem_1fr_auto]">
                <dt className="font-semibold">{name}</dt>
                <dd className="text-ink-2">{body}</dd>
                <dd>
                  <Badge tone={state === "Available" ? "success" : "neutral"}>{state}</Badge>
                </dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-6 py-16">
        <h2 className="max-w-2xl font-serif text-3xl font-semibold">Unpublished work stays unpublished</h2>
        <p className="mt-4 max-w-2xl text-ink-2">
          Each file is encrypted with its own key. Manuscripts are never added to a shared comparison database, used to
          train a model or sent to an outside provider unless you switch that on. When you delete a manuscript, its files
          are destroyed.
        </p>
        <Link href="/privacy" className="mt-4 inline-block font-medium text-link underline underline-offset-4">
          Read how your data is handled
        </Link>
      </section>
    </>
  );
}

function Specimen() {
  return (
    <figure>
      <div className="overflow-hidden rounded-lg border bg-surface shadow-[0_18px_50px_-24px_rgb(16_42_67/0.35)]">
        <div className="grid sm:grid-cols-[1fr_11rem]">
          <div className="space-y-4 p-6 font-serif text-[1.0625rem] leading-relaxed sm:p-8">
            <p>
              Coastal wetlands store carbon at rates that exceed most terrestrial forests.{" "}
              <mark className="rounded-sm bg-amber-wash px-0.5 text-ink">
                Much of this carbon is held in waterlogged soils, where decomposition is slow
                <sup className="ml-0.5 font-sans text-[0.65rem] font-semibold text-amber">1</sup>
              </mark>
              , and it can persist for centuries.
            </p>
            <p>
              <mark className="rounded-sm bg-teal-wash px-0.5 text-ink">
                Drainage reverses this balance within a few years
                <sup className="ml-0.5 font-sans text-[0.65rem] font-semibold text-teal">2</sup>
              </mark>{" "}
              (Author, Year).
            </p>
          </div>
          <div className="space-y-5 border-t bg-page p-5 text-[0.8125rem] leading-snug sm:border-t-0 sm:border-l">
            <div>
              <p className="font-semibold text-amber">1. Lightly edited</p>
              <p className="mt-1 text-ink-2">No citation nearby. Is a source missing?</p>
            </div>
            <div>
              <p className="font-semibold text-teal">2. Citation nearby</p>
              <p className="mt-1 text-ink-2">Citation in the same sentence.</p>
            </div>
          </div>
        </div>
      </div>
      <figcaption className="mt-3 text-[0.8125rem] text-ink-2">
        Illustration of the similarity view, using invented text. It is not a real result.
      </figcaption>
    </figure>
  );
}

import Link from "next/link";
import { Logo } from "@/components/logo";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(20rem,2fr)_3fr]">
      <aside className="hidden flex-col justify-between bg-navy p-10 text-white lg:flex">
        <Link href="/">
          <Logo />
        </Link>
        <p className="max-w-sm font-serif text-2xl leading-snug">
          Your manuscripts are encrypted, visible only to the people you choose, and deleted when you say so.
        </p>
        <p className="text-sm text-white/75">Similarity is not plagiarism. An indicator is not proof.</p>
      </aside>
      <main id="main" className="flex flex-col px-6 py-10 sm:px-12">
        <Link href="/" className="mb-10 lg:hidden">
          <Logo />
        </Link>
        <div className="my-auto w-full max-w-md lg:mx-auto">{children}</div>
      </main>
    </div>
  );
}

import Link from "next/link";
import type { ReactNode } from "react";
import { LanguageLink } from "@/components/language-link";
import { Logo } from "@/components/ui";

export default async function AuthLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ lang: string }>;
}) {
  const { lang } = await params;
  return (
    <div className="bg-plane flex min-h-dvh flex-col">
      <header className="flex items-center justify-between p-4 sm:px-6">
        <Link href={`/${lang}`} className="rounded-md p-1">
          <Logo />
        </Link>
        <LanguageLink className="hover:bg-white" />
      </header>
      <main id="main" className="grid flex-1 place-items-center p-4 pb-16">
        <div className="border-line w-full max-w-md rounded-lg border bg-white p-6 sm:p-8">
          {children}
        </div>
      </main>
    </div>
  );
}

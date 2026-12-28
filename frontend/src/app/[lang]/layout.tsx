import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-500.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "@fontsource/ibm-plex-sans-arabic/arabic-400.css";
import "@fontsource/ibm-plex-sans-arabic/arabic-500.css";
import "@fontsource/ibm-plex-sans-arabic/arabic-600.css";
import "../globals.css";

import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { direction, isLang, languages } from "@/i18n/config";
import { I18nProvider } from "@/i18n/context";
import { dictionaries } from "@/i18n/dictionaries";

export const generateStaticParams = () => languages.map((lang) => ({ lang }));

export async function generateMetadata({ params }: LayoutProps<"/[lang]">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLang(lang)) return {};
  const t = dictionaries[lang];
  return {
    title: { default: `${t.brand}: ${t.tagline}`, template: `%s · ${t.brand}` },
    description: t.landing.intro,
  };
}

export default async function RootLayout({ children, params }: LayoutProps<"/[lang]">) {
  const { lang } = await params;
  if (!isLang(lang)) notFound();
  const t = dictionaries[lang];
  return (
    <html lang={lang} dir={direction(lang)}>
      <body className="min-h-dvh font-sans antialiased">
        <a
          href="#main"
          className="bg-ink fixed start-3 top-3 z-50 -translate-y-20 rounded-md px-4 py-2 text-white focus:translate-y-0"
        >
          {t.skip}
        </a>
        <I18nProvider lang={lang} t={t}>
          {children}
        </I18nProvider>
      </body>
    </html>
  );
}

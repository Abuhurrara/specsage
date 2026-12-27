import { SearchX } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { LanguageLink } from "@/components/language-link";
import { ButtonLink, Logo } from "@/components/ui";
import { fill, isLang, type Dictionary } from "@/i18n/config";
import { dictionaries } from "@/i18n/dictionaries";

const REPOSITORY = "https://github.com/Abuhurrara/specsage";

export default async function LandingPage({ params }: PageProps<"/[lang]">) {
  const { lang } = await params;
  if (!isLang(lang)) notFound();
  const t = dictionaries[lang].landing;
  const pageLabel = fill(dictionaries[lang].chat.page, { page: 3 });
  return (
    <div className="overflow-x-clip">
      <header className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-4 sm:px-6">
        <Logo />
        <nav className="flex items-center gap-1">
          <LanguageLink />
          <Link
            href={`/${lang}/login`}
            className="hover:bg-plane inline-flex min-h-10 items-center rounded-md px-3 font-medium"
          >
            {t.signIn}
          </Link>
        </nav>
      </header>

      <main id="main">
        <section className="mx-auto grid max-w-6xl items-center gap-12 px-4 pt-10 pb-20 sm:px-6 lg:grid-cols-[1.05fr_1fr] lg:pt-16">
          <div>
            <h1 className="text-4xl leading-[1.15] font-semibold tracking-tight text-balance sm:text-6xl rtl:leading-[1.4]">
              {t.title} <span className="highlight animate-swipe">{t.titleMarked}</span>
            </h1>
            <p className="text-soft mt-6 max-w-xl text-lg">{t.intro}</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <ButtonLink href={`/${lang}/register`} className="px-5">
                {t.signUp}
              </ButtonLink>
              <ButtonLink href={REPOSITORY} variant="secondary" className="px-5">
                {t.code}
              </ButtonLink>
            </div>
          </div>
          <Example t={t} page={pageLabel} />
        </section>

        <section className="bg-plane">
          <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
            <h2 className="max-w-xl text-3xl font-semibold text-balance">{t.usesTitle}</h2>
            <dl className="border-edge mt-10 border-t">
              {t.uses.map((use) => (
                <div
                  key={use.name}
                  className="border-line grid gap-x-8 gap-y-2 border-b py-5 md:grid-cols-[12rem_1fr_1fr]"
                >
                  <dt className="text-lg font-semibold">{use.name}</dt>
                  <dd className="text-soft">{use.text}</dd>
                  <dd className="font-medium">{use.question}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <h2 className="text-3xl font-semibold">{t.stepsTitle}</h2>
          <ol className="mt-10 grid gap-10 md:grid-cols-3">
            {t.steps.map((step, index) => (
              <li key={step.name}>
                <span aria-hidden className="text-soft text-lg font-medium">
                  {index + 1}
                </span>
                <h3 className="mt-1 text-lg font-semibold">{step.name}</h3>
                <p className="text-soft mt-2">{step.text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section className="mx-auto grid max-w-6xl items-center gap-10 px-4 pb-16 sm:px-6 md:grid-cols-2">
          <div>
            <h2 className="text-3xl font-semibold text-balance">{t.honestTitle}</h2>
            <p className="text-soft mt-4">{t.honestText}</p>
          </div>
          <figure className="border-line rounded-lg border p-5 sm:p-6">
            <figcaption className="text-soft text-sm">{t.exampleLabel}</figcaption>
            <p className="mt-3 text-lg font-semibold">{t.honestQuestion}</p>
            <p className="border-edge mt-4 flex items-start gap-3 rounded-md border border-dashed p-4">
              <SearchX aria-hidden className="text-soft mt-0.5 size-5 shrink-0" />
              {t.honestAnswer}
            </p>
          </figure>
        </section>

        <section className="mx-auto max-w-6xl px-4 pb-20 sm:px-6">
          <h2 className="text-xl font-semibold">{t.factsTitle}</h2>
          <ul className="mt-4 grid gap-6 md:grid-cols-3">
            {t.facts.map((fact) => (
              <li key={fact} className="border-ink border-t pt-3">
                {fact}
              </li>
            ))}
          </ul>
        </section>
      </main>

      <footer className="border-line border-t">
        <div className="text-soft mx-auto flex max-w-6xl flex-wrap justify-between gap-4 px-4 py-6 sm:px-6">
          <p>{t.footer}</p>
          <a href={REPOSITORY} className="hover:text-ink underline">
            GitHub
          </a>
        </div>
      </footer>
    </div>
  );
}

/** What the product does, in one picture: an answer, and the sentence it comes from. */
function Example({ t, page }: { t: Dictionary["landing"]; page: string }) {
  return (
    <figure className="relative">
      <div className="border-line relative z-10 rounded-lg border bg-white p-5 shadow-sm sm:p-6">
        <p className="text-lg font-semibold">{t.exampleQuestion}</p>
        <p className="mt-3">
          {t.exampleAnswer}{" "}
          <span className="bg-marker inline-grid size-6 place-items-center rounded-sm text-sm font-semibold">
            1
          </span>
        </p>
      </div>
      <div className="bg-plane border-line ms-6 -mt-1 rounded-b-lg border border-t-0 sm:ms-12">
        <div className="flex justify-between gap-4 px-5 sm:px-6">
          <div className="pt-5">
            <p className="font-medium">
              <bdi>{t.exampleFile}</bdi>
            </p>
            <p className="text-soft text-sm">{t.exampleSection}</p>
          </div>
          <p className="bg-marker shrink-0 self-start rounded-b-sm px-3 pt-5 pb-2 text-sm font-semibold">
            {page}
          </p>
        </div>
        <p className="px-5 pt-4 pb-6 leading-loose sm:px-6">
          <span className="text-soft">{t.exampleBefore}</span>{" "}
          <mark className="highlight animate-swipe">{t.exampleQuote}</mark>{" "}
          <span className="text-soft">{t.exampleAfter}</span>
        </p>
      </div>
      <figcaption className="text-soft ms-6 mt-3 text-sm sm:ms-12">{t.exampleLabel}</figcaption>
    </figure>
  );
}

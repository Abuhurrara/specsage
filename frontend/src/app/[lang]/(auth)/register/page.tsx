import type { Metadata } from "next";
import { Suspense } from "react";
import { SignInPage } from "@/components/sign-in-page";
import { pageTitle } from "@/lib/metadata";

export const generateMetadata = (props: PageProps<"/[lang]/register">): Promise<Metadata> =>
  pageTitle(props.params, (t) => t.auth.signUp);

export default function Page() {
  return (
    <Suspense>
      <SignInPage mode="register" />
    </Suspense>
  );
}

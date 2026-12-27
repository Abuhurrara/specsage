import type { Metadata } from "next";
import { InvitePage } from "@/components/invite-page";
import { pageTitle } from "@/lib/metadata";

export const generateMetadata = (props: PageProps<"/[lang]/invite">): Promise<Metadata> =>
  pageTitle(props.params, (t) => t.auth.inviteTitle);

export default InvitePage;

import type { Metadata } from "next";
import { SettingsPage } from "@/components/settings-page";
import { pageTitle } from "@/lib/metadata";

export const generateMetadata = (props: PageProps<"/[lang]/app/settings">): Promise<Metadata> =>
  pageTitle(props.params, (t) => t.settings.title);

export default SettingsPage;

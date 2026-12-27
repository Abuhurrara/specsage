import type { Metadata } from "next";
import { DashboardPage } from "@/components/dashboard-page";
import { pageTitle } from "@/lib/metadata";

export const generateMetadata = (props: PageProps<"/[lang]/app/dashboard">): Promise<Metadata> =>
  pageTitle(props.params, (t) => t.dashboard.title);

export default DashboardPage;

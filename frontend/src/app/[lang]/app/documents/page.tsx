import type { Metadata } from "next";
import { DocumentsPage } from "@/components/documents-page";
import { pageTitle } from "@/lib/metadata";

export const generateMetadata = (props: PageProps<"/[lang]/app/documents">): Promise<Metadata> =>
  pageTitle(props.params, (t) => t.documents.title);

export default DocumentsPage;

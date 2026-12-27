import type { Metadata } from "next";
import { ChatPage } from "@/components/chat-page";
import { pageTitle } from "@/lib/metadata";

export const generateMetadata = (props: PageProps<"/[lang]/app/chat">): Promise<Metadata> =>
  pageTitle(props.params, (t) => t.chat.title);

export default ChatPage;

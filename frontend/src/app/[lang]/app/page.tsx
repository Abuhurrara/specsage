import { redirect } from "next/navigation";

export default async function Page({ params }: PageProps<"/[lang]/app">) {
  redirect(`/${(await params).lang}/app/chat`);
}

import { NextResponse, type NextRequest } from "next/server";
import { isLang } from "@/i18n/config";

/** Sends addresses without a language to the one the browser prefers. */
export function proxy(request: NextRequest) {
  const url = request.nextUrl.clone();
  if (isLang(url.pathname.split("/")[1] ?? "")) return NextResponse.next();
  const preferred = (request.headers.get("accept-language") ?? "")
    .split(",")
    .map((item) => item.trim().slice(0, 2).toLowerCase())
    .find(isLang);
  url.pathname = `/${preferred ?? "en"}${url.pathname}`;
  const response = NextResponse.redirect(url);
  response.headers.set("Vary", "Accept-Language");
  return response;
}

export const config = { matcher: ["/((?!api/|_next/|.*\\..*).*)"] };

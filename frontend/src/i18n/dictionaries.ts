import "server-only";
import { ar } from "./ar";
import type { Dictionary, Lang } from "./config";
import { en } from "./en";

export const dictionaries: Record<Lang, Dictionary> = { en, ar };

import type { components } from "@/lib/api/schema";

export type Lang = components["schemas"]["OutputLang"];
export type SpeechLang = components["schemas"]["SpeechLang"];

export const LANGS: readonly Lang[] = ["darija", "arabic", "french"];

export const LANG_META: Record<Lang, { htmlLang: string; dir: "rtl" | "ltr"; name: string; speech: SpeechLang }> = {
  darija: { htmlLang: "ar-MA", dir: "rtl", name: "الدارجة", speech: "ar-MA" },
  arabic: { htmlLang: "ar", dir: "rtl", name: "العربية", speech: "ar-MA" },
  french: { htmlLang: "fr", dir: "ltr", name: "Français", speech: "fr-FR" },
};

export const DEFAULT_LANG: Lang = "darija";

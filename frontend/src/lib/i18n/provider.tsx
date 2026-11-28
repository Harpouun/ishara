"use client";

import { createContext, useContext, type ReactNode } from "react";
import { LANG_META, type Lang } from "./languages";
import { MESSAGES, type Messages } from "./messages";

const LangContext = createContext<Lang | null>(null);

/**
 * Each half of the counter screen has its own reader, so language is scoped to a subtree:
 * the deaf person's half follows the screen language, the hearing half follows the output language.
 */
export function LangScope({
  lang,
  children,
  className,
  as: Tag = "div",
}: {
  lang: Lang;
  children: ReactNode;
  className?: string;
  as?: "div" | "section" | "main";
}) {
  const meta = LANG_META[lang];
  return (
    <LangContext.Provider value={lang}>
      <Tag lang={meta.htmlLang} dir={meta.dir} className={className}>
        {children}
      </Tag>
    </LangContext.Provider>
  );
}

export function useLang(): Lang {
  const lang = useContext(LangContext);
  if (!lang) throw new Error("useLang must be used inside a LangScope");
  return lang;
}

export function useT(): Messages {
  return MESSAGES[useLang()];
}

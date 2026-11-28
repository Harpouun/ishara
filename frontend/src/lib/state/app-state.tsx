"use client";

import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Context, OutputLang, Session } from "@/lib/api/types";
import { DEFAULT_LANG, LANG_META, type Lang } from "@/lib/i18n/languages";

export interface Conversation {
  context: Context;
  outputLang: OutputLang;
  session: Session;
}

interface AppState {
  /** The deaf person's screen language, chosen on the start screen. */
  uiLang: Lang;
  setUiLang(lang: Lang): void;
  conversation: Conversation | null;
  setConversation(conversation: Conversation | null): void;
}

const AppStateContext = createContext<AppState | null>(null);

/** Memory only, for the lifetime of the tab: nothing about a conversation is ever written to storage. */
export function AppStateProvider({ children }: { children: ReactNode }) {
  const [uiLang, setUiLang] = useState<Lang>(DEFAULT_LANG);
  const [conversation, setConversation] = useState<Conversation | null>(null);

  useEffect(() => {
    const meta = LANG_META[uiLang];
    document.documentElement.lang = meta.htmlLang;
    document.documentElement.dir = meta.dir;
  }, [uiLang]);

  const value = useMemo(() => ({ uiLang, setUiLang, conversation, setConversation }), [uiLang, conversation]);
  return <AppStateContext.Provider value={value}>{children}</AppStateContext.Provider>;
}

export function useAppState(): AppState {
  const state = useContext(AppStateContext);
  if (!state) throw new Error("useAppState must be used inside AppStateProvider");
  return state;
}

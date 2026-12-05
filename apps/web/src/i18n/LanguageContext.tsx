import { createContext, useCallback, useContext, useLayoutEffect, useMemo, useState, type ReactNode } from "react";
import enDictionary from "./en";

export type Lang = "ar" | "en";

interface LanguageContextValue {
  lang: Lang;
  dir: "rtl" | "ltr";
  locale: string;
  isEnglish: boolean;
  setLang: (lang: Lang) => void;
  toggleLang: () => void;
  t: (text: string) => string;
}

const STORAGE_KEY = "sentinelx-lang";
const en: Record<string, string> = enDictionary;
const LanguageContext = createContext<LanguageContextValue | null>(null);

const readLang = (): Lang => {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    return saved === "en" || saved === "ar" ? saved : "ar";
  } catch {
    return "ar";
  }
};

const applyToDocument = (lang: Lang) => {
  const root = document.documentElement;
  root.lang = lang;
  root.dir = lang === "ar" ? "rtl" : "ltr";
};

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Lang>(readLang);

  // Apply language/direction before paint so there is no flash.
  useLayoutEffect(() => {
    applyToDocument(lang);
    try {
      localStorage.setItem(STORAGE_KEY, lang);
    } catch {
      // Storage unavailable: the choice lasts for this session only.
    }
  }, [lang]);

  // Source text in the code is Arabic; English is looked up from the dictionary.
  const t = useCallback((text: string) => (lang === "en" ? en[text] ?? text : text), [lang]);

  const value = useMemo<LanguageContextValue>(
    () => ({
      lang,
      dir: lang === "ar" ? "rtl" : "ltr",
      locale: lang === "ar" ? "ar-EG" : "en-US",
      isEnglish: lang === "en",
      setLang,
      toggleLang: () => setLang((l) => (l === "ar" ? "en" : "ar")),
      t,
    }),
    [lang, t]
  );

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLanguage(): LanguageContextValue {
  const ctx = useContext(LanguageContext);
  if (!ctx) throw new Error("useLanguage must be used inside LanguageProvider");
  return ctx;
}
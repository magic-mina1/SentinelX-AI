import React, { createContext, useContext, useCallback, useLayoutEffect, useMemo, useState } from 'react';
import en from './en';

const STORAGE_KEY = 'sentinelx-lang';
const LanguageContext = createContext(null);

const readLang = () => {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    return saved === 'en' || saved === 'ar' ? saved : 'ar';
  } catch {
    return 'ar';
  }
};

const applyToDocument = (lang) => {
  const root = document.documentElement;
  root.lang = lang;
  root.dir = lang === 'ar' ? 'rtl' : 'ltr';
};

export const LanguageProvider = ({ children }) => {
  const [lang, setLang] = useState(readLang);

  // Apply language/direction before paint so there is no flash.
  useLayoutEffect(() => {
    applyToDocument(lang);
    try { localStorage.setItem(STORAGE_KEY, lang); } catch {}
  }, [lang]);

  // Source text in the code is Arabic; English is looked up from the dictionary.
  const t = useCallback(
    (text) => (lang === 'en' ? en[text] ?? text : text),
    [lang]
  );

  const value = useMemo(
    () => ({
      lang,
      dir: lang === 'ar' ? 'rtl' : 'ltr',
      locale: lang === 'ar' ? 'ar-EG' : 'en-US',
      isEnglish: lang === 'en',
      setLang,
      toggleLang: () => setLang((l) => (l === 'ar' ? 'en' : 'ar')),
      t,
    }),
    [lang, t]
  );

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
};

export const useLanguage = () => useContext(LanguageContext);

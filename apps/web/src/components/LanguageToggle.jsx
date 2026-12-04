import React from 'react';
import { Globe } from 'lucide-react';
import { useLanguage } from '@/i18n/LanguageContext';

/**
 * Segmented AR | EN switch with a sliding gradient thumb.
 * dir="ltr" keeps the visual order (AR left, EN right) in both languages.
 */
export default function LanguageToggle({ className = '' }) {
  const { lang, setLang } = useLanguage();
  const isEn = lang === 'en';

  const base =
    'relative z-10 flex-1 h-full flex items-center justify-center text-xs font-bold tracking-wide transition-colors duration-300 rounded-full';

  return (
    <div
      dir="ltr"
      role="group"
      aria-label={isEn ? 'Language' : 'اللغة'}
      className={`flex items-center gap-2 ${className}`}
    >
      <Globe className="w-4 h-4 text-[#64748B] hidden sm:block" aria-hidden="true" />
      <div className="relative flex items-center w-[88px] h-9 p-[3px] rounded-full bg-[#0C1423] border border-[#1E2A3E] shadow-inner">
        <span
          aria-hidden="true"
          className={`absolute top-[3px] bottom-[3px] left-[3px] w-[calc(50%-3px)] rounded-full bg-gradient-to-br from-[#3B82F6] to-[#A78BFA] shadow-lg shadow-[#3B82F6]/30 transition-transform duration-300 ease-out ${
            isEn ? 'translate-x-full' : 'translate-x-0'
          }`}
        />
        <button
          type="button"
          onClick={() => setLang('ar')}
          aria-pressed={!isEn}
          className={`${base} ${!isEn ? 'text-white' : 'text-[#94A3B8] hover:text-white'}`}
        >
          AR
        </button>
        <button
          type="button"
          onClick={() => setLang('en')}
          aria-pressed={isEn}
          className={`${base} ${isEn ? 'text-white' : 'text-[#94A3B8] hover:text-white'}`}
        >
          EN
        </button>
      </div>
    </div>
  );
}

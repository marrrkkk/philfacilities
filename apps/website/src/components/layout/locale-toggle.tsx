"use client";

import { LOCALES, type Locale } from "@/lib/i18n";
import { setLocale, useLocale } from "@/lib/use-locale";

const LABELS: Record<Locale, string> = {
  en: "EN",
  fil: "FIL",
  ceb: "CEB",
};

/** Interface-language switcher for the header (chrome strings only). */
export function LocaleToggle() {
  const locale = useLocale();
  return (
    <label className="flex items-center gap-[5px] font-sans text-[19px] leading-[25px] text-white">
      <span className="sr-only">Language</span>
      <select
        aria-label="Language"
        value={locale}
        onChange={(event) => setLocale(event.target.value as Locale)}
        className="border border-white bg-[#1d70b8] px-[6px] py-[3px] font-sans text-[16px] leading-[20px] text-white"
      >
        {LOCALES.map((code) => (
          <option key={code} value={code}>
            {LABELS[code]}
          </option>
        ))}
      </select>
    </label>
  );
}

"use client";

import Link from "next/link";

import { t } from "@/lib/i18n";
import { HEALTH_SERVICES, healthServiceHref } from "@/lib/health-services";
import { useLocale } from "@/lib/use-locale";

/**
 * "Find by service" entry points: plain-word links into the directory's
 * existing subtype filters. Server-safe (no hooks); results stay
 * shareable/reloadable through the URL like every other directory filter.
 */
export function HealthServiceChips({ regionCode }: { regionCode?: string }) {
  const locale = useLocale();
  const current = regionCode ? new URLSearchParams({ region_code: regionCode }) : undefined;
  return (
    <div>
      <h2 className="mb-[10px] font-sans text-[24px] font-bold leading-[30px]">{t(locale, "find_by_service")}</h2>
      <p className="mb-[15px] max-w-2xl font-sans text-[19px] leading-[25px] text-[#484949]">
        Looking for a particular kind of health facility? These shortcuts open the directory
        filtered to that facility type.
      </p>
      <ul className="m-0 flex list-none flex-wrap gap-[10px] p-0">
        {HEALTH_SERVICES.map((service) => (
          <li key={service.code}>
            <Link
              href={healthServiceHref(service, current)}
              className="inline-block border border-[#505a5f] bg-white px-[12px] py-[6px] font-sans text-[19px] leading-[25px] text-[#0b0c0c] no-underline visited:text-[#0b0c0c] hover:bg-[#f3f2f1] hover:underline"
              title={service.description}
            >
              {service.label}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

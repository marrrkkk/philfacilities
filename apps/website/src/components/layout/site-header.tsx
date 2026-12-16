"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";

import { t, type UiKey } from "@/lib/i18n";
import { useLocale } from "@/lib/use-locale";
import { LocaleToggle } from "@/components/layout/locale-toggle";
import { cn } from "@/lib/utils";

const links: { href: string; labelKey: UiKey }[] = [
  { href: "/directory", labelKey: "nav_directory" },
  { href: "/map", labelKey: "nav_map" },
  { href: "/emergency", labelKey: "nav_emergency" },
  { href: "/data", labelKey: "nav_data" },
  { href: "/methodology", labelKey: "nav_methodology" },
  { href: "/api", labelKey: "nav_api" },
  { href: "/mcp", labelKey: "nav_mcp" },
  { href: "/about", labelKey: "nav_about" },
];

/**
 * Single-bar header in the GOV.UK refreshed-brand style: brand-blue bar with
 * the PhilFacilities wordmark at left and white navigation items at right on
 * the same row. PhilFacilities is not on a gov.uk domain, so it uses its own
 * PF mark/wordmark (generic-header pattern) instead of the GOV.UK logotype.
 * The active item carries a 5px white underline; below the tablet breakpoint
 * the list collapses behind a Menu toggle.
 */
export function SiteHeader() {
  const locale = useLocale();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const menuButtonRef = useRef<HTMLButtonElement>(null);

  // The header stays mounted across soft navigations (adjust-state-during-
  // render pattern), so close the mobile menu whenever the route changes:
  // link click, back/forward, or redirect.
  const [prevPathname, setPrevPathname] = useState(pathname);
  if (pathname !== prevPathname) {
    setPrevPathname(pathname);
    setOpen(false);
  }

  useEffect(() => {
    if (!open) return;

    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      menuButtonRef.current?.focus();
    };

    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, [open]);

  const isActive = (href: string) =>
    !!pathname && (pathname === href || (href !== "/" && pathname.startsWith(`${href}/`)));

  return (
    <header className="sticky top-0 z-50 bg-[#1d70b8] text-white">
      <div className="container-page">
        <div className="flex flex-wrap items-center pb-3 pt-4">
          <Link
            href="/"
            prefetch
            onClick={() => setOpen(false)}
            className="inline-flex items-center gap-[7px] font-sans text-white no-underline visited:text-white hover:text-white"
          >
            <span
              aria-hidden="true"
              className="inline-flex h-[30px] w-[30px] shrink-0 items-center justify-center bg-white text-[15px] font-bold leading-none text-[#1d70b8]"
            >
              PF
            </span>
            <span className="text-[31px] font-bold leading-none tracking-[-0.015em]">
              PhilFacilities
            </span>
          </Link>

          <div className="ml-auto nav:hidden">
            <button
              ref={menuButtonRef}
              type="button"
              className="flex h-[31px] items-center gap-[5px] font-sans text-[19px] font-bold leading-[25px] text-white no-underline hover:text-white nav:hidden"
              aria-expanded={open}
              aria-controls={panelId}
              onClick={() => setOpen((value) => !value)}
            >
              {t(locale, "menu")}
              <ChevronDown
                aria-hidden="true"
                className={cn("size-5 transition-transform", open && "rotate-180")}
              />
            </button>
          </div>

          {/* Hidden in the 1025–1279px band: brand + 8 links already fill
              the bar there, and showing the toggle wrapped the header to
              two rows (design-token height test). Visible on mobile
              (beside Menu) and at ≥1280px. */}
          <div className="ml-[16px] flex items-center min-[1025px]:hidden min-[1280px]:flex nav:ml-[24px]">
            <LocaleToggle />
          </div>

          <nav
            id={panelId}
            aria-label="Main navigation"
            onKeyDown={(event) => {
              // Belt-and-braces with the document listener in the effect
              // above: React synthetic delegation is active as soon as the
              // header hydrates, so an Escape pressed from a nav link
              // closes the menu even if the passive effect has not run yet.
              if (event.key === "Escape") {
                setOpen(false);
                menuButtonRef.current?.focus();
              }
            }}
            className={cn(
              "w-full nav:ml-auto nav:w-auto nav:flex nav:flex-wrap nav:items-center",
              open ? "flex flex-col" : "hidden nav:flex",
            )}
          >
            <ul className="m-0 flex list-none flex-col p-0 font-sans text-[19px] leading-[25px] nav:flex-row nav:flex-wrap nav:items-center">
              {links.map((link) => {
                const active = isActive(link.href);
                return (
                  <li
                    key={link.href}
                    className={cn(
                      "nav:ml-[24px] nav:first:ml-0",
                      active &&
                        "border-l-[5px] border-white pl-[10px] nav:border-l-0 nav:pl-0 nav:shadow-[inset_0_-5px_0_#ffffff]",
                    )}
                  >
                    <Link
                      href={link.href}
                      prefetch
                      onClick={() => setOpen(false)}
                      aria-current={active ? "page" : undefined}
                      className={cn(
                        "block py-[10px] text-white no-underline visited:text-white hover:text-white hover:underline nav:py-0",
                        active && "font-bold hover:no-underline",
                      )}
                    >
                      {t(locale, link.labelKey)}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>
        </div>
      </div>
    </header>
  );
}

"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import type { MethodologySection } from "@/lib/methodology";
import { cn } from "@/lib/utils";

/**
 * In-page navigation for the long methodology document. The active section is
 * a progressive enhancement: every link is a real anchor and works with JS off.
 */
export function MethodologyNav({ sections }: { sections: MethodologySection[] }) {
  const [active, setActive] = useState(sections[0]?.id ?? "");

  useEffect(() => {
    const nodes = sections
      .map((section) => document.getElementById(section.id))
      .filter((node): node is HTMLElement => node !== null);
    if (nodes.length === 0) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible[0]) setActive(visible[0].target.id);
      },
      { rootMargin: "-100px 0px -65% 0px" },
    );

    for (const node of nodes) observer.observe(node);
    return () => observer.disconnect();
  }, [sections]);

  return (
    <nav aria-label="On this page" className="border border-border bg-white p-4 lg:sticky lg:top-24">
      <p className="eyebrow text-muted-foreground">On this page</p>
      <ol className="mt-3 flex flex-wrap gap-x-4 gap-y-1 lg:flex-col lg:gap-0">
        {sections.map((section, index) => {
          const isActive = active === section.id;
          return (
            <li key={section.id} className="lg:border-l-2 lg:border-border" data-active={isActive}>
              <Link
                href={`#${section.id}`}
                aria-current={isActive ? "location" : undefined}
                className={cn(
                  "flex gap-2 py-1.5 font-ui text-[13px] leading-snug no-underline lg:pl-3",
                  isActive
                    ? "-ml-px border-l-2 border-primary font-bold text-primary lg:ml-[-2px]"
                    : "text-muted-foreground hover:text-primary",
                )}
              >
                <span aria-hidden="true" className="font-mono text-[11px] text-muted-foreground">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <span>{section.label}</span>
              </Link>
            </li>
          );
        })}
      </ol>
      <p className="mt-4 border-t border-border pt-3 font-sans text-xs leading-relaxed text-muted-foreground">
        The code map below links each step to its module. The
        <Link href="/data/dictionary" className="ml-1 font-ui font-bold text-primary">
          data dictionary
        </Link>{" "}
        defines the fields you will see.
      </p>
    </nav>
  );
}

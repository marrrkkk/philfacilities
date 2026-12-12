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
    <nav aria-label="On this page" className="lg:sticky lg:top-24">
      <p className="mb-[15px] font-sans text-[19px] font-bold leading-[25px]">On this page</p>
      <ol className="m-0 flex flex-wrap gap-x-[20px] gap-y-[5px] p-0 font-sans text-base leading-[20px] lg:flex-col lg:flex-nowrap lg:gap-y-0">
        {sections.map((section, index) => {
          const isActive = active === section.id;
          return (
            <li key={section.id} className="lg:border-l-2 lg:border-[#cecece]" data-active={isActive}>
              <Link
                href={`#${section.id}`}
                aria-current={isActive ? "location" : undefined}
                className={cn(
                  "flex gap-[10px] py-[10px] text-[#0b0c0c] no-underline visited:text-[#0b0c0c] hover:text-[#0b0c0c] hover:underline lg:pl-[15px]",
                  isActive && "-ml-px border-l-2 border-[#1d70b8] font-bold lg:ml-[-2px]",
                )}
              >
                <span aria-hidden="true" className="text-[#484949]">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <span>{section.label}</span>
              </Link>
            </li>
          );
        })}
      </ol>
      <p className="mb-0 mt-[20px] border-t border-[#cecece] pt-[15px] font-sans text-base leading-[20px] text-[#484949]">
        The code map below links each step to its module. The{" "}
        <Link href="/data/dictionary">data dictionary</Link> defines the fields you will see.
      </p>
    </nav>
  );
}

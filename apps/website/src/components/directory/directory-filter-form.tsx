"use client";

import { type FormEvent, type ReactNode } from "react";

import {
  useDirectorySearch,
  type DirectoryFilterParams,
} from "@/components/directory/directory-search";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/**
 * Filter controls stay in the page tree but submit through the search context,
 * so applying them never navigates and never drops the current query.
 */
export function DirectoryFilterForm({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  const { applyFilters } = useDirectorySearch();

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const overrides: DirectoryFilterParams = {};
    for (const element of Array.from(event.currentTarget.elements)) {
      if (element instanceof HTMLInputElement || element instanceof HTMLSelectElement) {
        if (!element.name) continue;
        overrides[element.name] = element.value || undefined;
      }
    }
    // The controlled search input owns the query; filters must not overwrite it.
    delete overrides.q;
    applyFilters(overrides);
  };

  return (
    <form method="get" action="" className={className} onSubmit={onSubmit}>
      {children}
    </form>
  );
}

/** Live count of active advanced filters, including in-place changes. */
export function DirectoryFilterSummary({ keys }: { keys: string[] }) {
  const { activeParams } = useDirectorySearch();
  const count = keys.filter((key) => Boolean(activeParams[key])).length;
  return (
    <>
      More filters
      {count > 0 ? <span className="text-[#484949]"> ({count} active)</span> : null}
    </>
  );
}

export function DirectoryFilterActions() {
  const { isSearching, resetFilters } = useDirectorySearch();

  return (
    <div className="flex items-start gap-[15px] pt-[30px]">
      <button
        type="submit"
        disabled={isSearching}
        className={cn(buttonVariants({ variant: "outline" }), "flex-1")}
      >
        Apply filters
      </button>
      <button
        type="button"
        disabled={isSearching}
        onClick={resetFilters}
        className={cn(buttonVariants({ variant: "link" }), "mt-[7px]")}
      >
        Reset
      </button>
    </div>
  );
}

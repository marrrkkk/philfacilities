import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export function DataRow({
  label,
  children,
  stacked = false,
}: {
  label: string;
  children: ReactNode;
  stacked?: boolean;
}) {
  return (
    <div
      className={cn(
        "grid gap-1 border-b border-border py-3 last:border-b-0",
        !stacked && "sm:grid-cols-[12rem_1fr] sm:gap-4",
      )}
    >
      <dt className="font-ui text-xs font-bold uppercase tracking-wide text-muted-foreground">{label}</dt>
      <dd className="min-w-0 break-words font-sans text-sm">{children}</dd>
    </div>
  );
}

export function Section({
  id,
  title,
  description,
  children,
}: {
  id?: string;
  title: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <section id={id} className="scroll-mt-24 border-t border-border pt-8">
      <h2 className="font-display text-2xl font-extrabold tracking-tight sm:text-3xl">{title}</h2>
      {description ? (
        <p className="mt-2 max-w-3xl font-sans text-sm leading-relaxed text-muted-foreground">
          {description}
        </p>
      ) : null}
      <div className="mt-5">{children}</div>
    </section>
  );
}


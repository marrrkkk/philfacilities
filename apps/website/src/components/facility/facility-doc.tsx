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
        "grid gap-1 border-b border-[#cecece] py-[10px] last:border-b-0",
        !stacked && "sm:grid-cols-[18rem_1fr] sm:gap-5",
      )}
    >
      <dt className="font-sans text-[19px] leading-[25px] text-[#1a65a6]">{label}</dt>
      <dd className="m-0 min-w-0 break-words font-sans text-[19px] leading-[25px]">{children}</dd>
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
    <section id={id} className="scroll-mt-24 border-t border-[#cecece] pt-[30px]">
      <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">{title}</h2>
      {description ? (
        <p className="mb-[15px] max-w-3xl font-sans text-[19px] leading-[25px]">{description}</p>
      ) : null}
      <div className="mt-5">{children}</div>
    </section>
  );
}


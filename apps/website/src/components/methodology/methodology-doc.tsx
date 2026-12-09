import type { ReactNode } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import type { KeyValue } from "@/lib/methodology";

export function DocSection({
  id,
  number,
  title,
  lede,
  children,
}: {
  id: string;
  number: number;
  title: string;
  lede: string;
  children: ReactNode;
}) {
  return (
    <section
      id={id}
      aria-labelledby={`${id}-heading`}
      className="scroll-mt-24 border-t border-border pt-10"
    >
      <div className="flex items-start gap-4">
        <span
          aria-hidden="true"
          className="mt-1 flex size-9 shrink-0 items-center justify-center border border-primary font-ui text-xs font-bold text-primary"
        >
          {String(number).padStart(2, "0")}
        </span>
        <div>
          <h2 id={`${id}-heading`} className="font-display text-3xl font-extrabold leading-tight">
            {title}
          </h2>
          <p className="mt-2 max-w-3xl font-sans text-base leading-relaxed text-muted-foreground">{lede}</p>
        </div>
      </div>
      <div className="mt-6 space-y-6">{children}</div>
    </section>
  );
}

export function DataTable({
  label,
  columns,
  rows,
}: {
  label: string;
  columns: [string, string];
  rows: KeyValue[];
}) {
  return (
    <div
      role="region"
      aria-label={label}
      tabIndex={0}
      className="table-scroll border border-border bg-white"
    >
      <table className="w-full min-w-[36rem] border-collapse text-left font-sans text-sm">
        <caption className="sr-only">{label}</caption>
        <thead className="bg-secondary">
          <tr>
            <th scope="col" className="w-2/5 p-3 font-ui text-xs font-bold uppercase tracking-wide">
              {columns[0]}
            </th>
            <th scope="col" className="p-3 font-ui text-xs font-bold uppercase tracking-wide">
              {columns[1]}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.term} className="border-t border-border align-top">
              <th scope="row" className="p-3 font-ui text-[13px] font-bold text-foreground">
                {row.term}
              </th>
              <td className="p-3 text-[13px] leading-relaxed text-muted-foreground">{row.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Note({ title, children, tone = "info" }: { title: string; children: ReactNode; tone?: "info" | "warning" }) {
  return (
    <Alert tone={tone}>
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>{children}</AlertDescription>
    </Alert>
  );
}


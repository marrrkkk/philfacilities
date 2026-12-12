import type { ReactNode } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import type { KeyValue } from "@/lib/methodology";

export function DocSection({
  id,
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
      className="scroll-mt-24 border-t border-[#cecece] pt-[30px]"
    >
      <h2 id={`${id}-heading`} className="mb-[15px] font-sans text-[36px] font-bold leading-[40px]">
        {title}
      </h2>
      <p className="mb-[20px] max-w-3xl font-sans text-[19px] leading-[25px]">{lede}</p>
      <div className="space-y-[30px]">{children}</div>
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
    <div role="region" aria-label={label} tabIndex={0} className="table-scroll">
      <table className="w-full min-w-[36rem] border-collapse text-left font-sans">
        <caption className="sr-only">{label}</caption>
        <thead>
          <tr>
            <th scope="col" className="w-2/5">
              {columns[0]}
            </th>
            <th scope="col">{columns[1]}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.term} className="align-top">
              <th scope="row">{row.term}</th>
              <td>{row.value}</td>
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


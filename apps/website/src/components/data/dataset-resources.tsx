"use client";

import Link from "next/link";
import { ChevronLeft, ChevronRight, Download, ExternalLink } from "lucide-react";
import { useId, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { buttonVariants } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { formatFileSize } from "@/lib/format";
import { cn } from "@/lib/utils";

export type DatasetResource = {
  id: string;
  name: string;
  format: string;
  sizeBytes: number | null;
  description: string;
  sourceUrl: string | null;
  /** True only when the recorded source URL points at a file, not a web page. */
  downloadable: boolean;
};

const PAGE_SIZES = [10, 25, 50];

export function DatasetResources({ resources }: { resources: DatasetResource[] }) {
  const [pageSize, setPageSize] = useState(10);
  const [page, setPage] = useState(1);
  const selectId = useId();

  const total = resources.length;
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  const current = Math.min(page, pageCount);
  const start = total === 0 ? 0 : (current - 1) * pageSize + 1;
  const end = Math.min(current * pageSize, total);
  const visible = resources.slice(start - 1, end);

  return (
    <section>
      <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Resources</h2>

      <div className="flex flex-wrap items-center justify-between gap-3 font-sans text-base leading-[20px] text-[#484949]">
        <p className="m-0">
          Showing {start}–{end} of {total} resources
        </p>
        <div className="flex items-center gap-[10px]">
          <label htmlFor={selectId} className="font-sans text-[19px] leading-[25px]">
            Items per page
          </label>
          <Select
            id={selectId}
            value={pageSize}
            onChange={(event) => {
              setPageSize(Number(event.target.value));
              setPage(1);
            }}
            className="h-10 w-24"
          >
            {PAGE_SIZES.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </Select>
        </div>
      </div>

      <Alert tone="info" className="mt-[20px]">
        <AlertDescription>
          New to these file formats?{" "}
          <Link href="/data/dictionary">We have guides to help you get started.</Link>
        </AlertDescription>
      </Alert>

      <div role="region" aria-label="Dataset resources" tabIndex={0} className="table-scroll mt-[20px]">
        <table className="w-full min-w-[52rem] border-collapse text-left font-sans">
          <caption className="sr-only">Files and releases recorded for this dataset</caption>
          <thead>
            <tr>
              <th scope="col" className="border-b border-border p-3">
                Name
              </th>
              <th scope="col" className="border-b border-border p-3">
                Format
              </th>
              <th scope="col" className="border-b border-border p-3">
                Size
              </th>
              <th scope="col" className="border-b border-border p-3">
                Description
              </th>
              <th scope="col" className="border-b border-border p-3 text-right">
                Actions
              </th>
            </tr>
          </thead>
          <tbody>
            {visible.map((resource) => {
              const parts = resource.description.split(" · ");
              const shaPart = parts.find((part) => part.startsWith("SHA-256 "));
              const mainDescription = parts.filter((part) => part !== shaPart).join(" · ");
              return (
                <tr key={resource.id} className="align-top">
                  <td className="border-b border-border p-3">
                    {resource.sourceUrl ? (
                      <a
                        href={resource.sourceUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="font-sans font-bold"
                      >
                        {resource.name}
                      </a>
                    ) : (
                      <span className="font-sans font-bold">{resource.name}</span>
                    )}
                  </td>
                  <td className="border-b border-border p-3 font-bold uppercase">{resource.format}</td>
                  <td className="border-b border-border p-3 tabular-nums">
                    {formatFileSize(resource.sizeBytes)}
                  </td>
                  <td className="border-b border-border p-3">
                    <span title={mainDescription} className="line-clamp-3 text-base leading-[20px] text-[#484949]">
                      {mainDescription}
                    </span>
                    {shaPart ? (
                      <span className="mt-[5px] block break-all font-mono text-sm leading-[20px] text-[#484949]">
                        {shaPart}
                      </span>
                    ) : null}
                  </td>
                  <td className="border-b border-border p-3">
                    <div className="flex items-center justify-end gap-[15px]">
                      {resource.sourceUrl && resource.downloadable ? (
                        <a
                          href={resource.sourceUrl}
                          aria-label={`Download ${resource.name}`}
                          className="inline-flex items-center gap-1 font-sans text-base leading-[20px]"
                        >
                          <Download aria-hidden="true" className="size-4" />
                          Download
                        </a>
                      ) : null}
                      {resource.sourceUrl ? (
                        <a
                          href={resource.sourceUrl}
                          target="_blank"
                          rel="noreferrer"
                          aria-label={`Open ${resource.name} at the source`}
                          className="inline-flex items-center gap-1 font-sans text-base leading-[20px]"
                        >
                          <ExternalLink aria-hidden="true" className="size-4" />
                          Open
                        </a>
                      ) : (
                        <span className="text-base leading-[20px] text-[#484949]">No public URL</span>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {total === 0 ? (
          <p className="border-b border-[#cecece] py-[15px] font-sans text-[19px] leading-[25px]">
            No release files are recorded for this dataset.
          </p>
        ) : null}
      </div>

      <div className="mt-[20px] flex flex-wrap items-center justify-between gap-3 font-sans text-base leading-[20px]">
        <button
          type="button"
          disabled={current === 1}
          onClick={() => setPage(current - 1)}
          className={cn(buttonVariants({ variant: "outline", size: "sm" }))}
        >
          <ChevronLeft aria-hidden="true" className="size-4" /> Prev
        </button>
        <p className="m-0 text-[#484949]">
          Page {current} of {pageCount}
        </p>
        <button
          type="button"
          disabled={current === pageCount}
          onClick={() => setPage(current + 1)}
          className={cn(buttonVariants({ variant: "outline", size: "sm" }))}
        >
          Next <ChevronRight aria-hidden="true" className="size-4" />
        </button>
      </div>
    </section>
  );
}

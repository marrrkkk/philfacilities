"use client";

import Link from "next/link";
import { ChevronLeft, ChevronRight, Download, ExternalLink, Info } from "lucide-react";
import { useId, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Select } from "@/components/ui/input";
import { formatFileSize } from "@/lib/format";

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
    <section className="mt-6">
      <h2 className="font-display text-2xl font-extrabold">Resources</h2>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3 font-sans text-sm text-[#5a5a58]">
        <p>
          Showing {start}–{end} of {total} resources
        </p>
        <div className="flex items-center gap-2">
          <label htmlFor={selectId} className="font-ui text-xs font-bold uppercase tracking-wide">
            Items per page
          </label>
          <Select
            id={selectId}
            value={pageSize}
            onChange={(event) => {
              setPageSize(Number(event.target.value));
              setPage(1);
            }}
            className="h-9 w-20"
          >
            {PAGE_SIZES.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </Select>
        </div>
      </div>

      <Alert tone="info" className="mt-4">
        <AlertDescription className="flex items-start gap-2">
          <Info aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-[#0038a8]" />
          <span>
            New to these file formats?{" "}
            <Link href="/data/dictionary" className="font-bold underline">
              We have guides to help you get started.
            </Link>
          </span>
        </AlertDescription>
      </Alert>

      <div
        role="region"
        aria-label="Dataset resources"
        tabIndex={0}
        className="table-scroll mt-4 border border-[#d1d8e6] bg-white"
      >
        <table className="w-full min-w-[52rem] border-collapse text-left font-sans text-sm">
          <caption className="sr-only">Files and releases recorded for this dataset</caption>
          <thead className="bg-[#f4f7fc] font-ui text-xs uppercase tracking-wide text-[#5a5a58]">
            <tr>
              <th scope="col" className="border-b border-[#d1d8e6] p-3">
                Name
              </th>
              <th scope="col" className="border-b border-[#d1d8e6] p-3">
                Format
              </th>
              <th scope="col" className="border-b border-[#d1d8e6] p-3">
                Size
              </th>
              <th scope="col" className="border-b border-[#d1d8e6] p-3">
                Description
              </th>
              <th scope="col" className="border-b border-[#d1d8e6] p-3 text-right">
                Actions
              </th>
            </tr>
          </thead>
          <tbody>
            {visible.map((resource) => (
              <tr key={resource.id} className="align-top hover:bg-[#f9fbff]">
                <td className="border-b border-[#d1d8e6] p-3">
                  {resource.sourceUrl ? (
                    <a
                      href={resource.sourceUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="font-ui text-sm font-bold text-[#0038a8] underline"
                    >
                      {resource.name}
                    </a>
                  ) : (
                    <span className="font-ui text-sm font-bold">{resource.name}</span>
                  )}
                </td>
                <td className="border-b border-[#d1d8e6] p-3 font-ui text-xs font-bold uppercase">
                  {resource.format}
                </td>
                <td className="border-b border-[#d1d8e6] p-3 font-ui text-xs">
                  {formatFileSize(resource.sizeBytes)}
                </td>
                <td className="border-b border-[#d1d8e6] p-3">
                  <span className="line-clamp-2 block max-w-md text-xs text-[#5a5a58]" title={resource.description}>
                    {resource.description}
                  </span>
                </td>
                <td className="border-b border-[#d1d8e6] p-3">
                  <div className="flex items-center justify-end gap-2">
                    {resource.sourceUrl && resource.downloadable ? (
                      <a
                        href={resource.sourceUrl}
                        aria-label={`Download ${resource.name}`}
                        title="Download source file"
                        className="text-[#0038a8] hover:underline"
                      >
                        <Download aria-hidden="true" className="size-4" />
                      </a>
                    ) : null}
                    {resource.sourceUrl ? (
                      <a
                        href={resource.sourceUrl}
                        target="_blank"
                        rel="noreferrer"
                        aria-label={`Open ${resource.name} at the source`}
                        title="Open at the source"
                        className="text-[#0038a8] hover:underline"
                      >
                        <ExternalLink aria-hidden="true" className="size-4" />
                      </a>
                    ) : (
                      <span className="text-xs text-[#5a5a58]">No public URL</span>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {total === 0 ? (
          <p className="p-4 font-sans text-sm text-[#5a5a58]">
            No release files are recorded for this dataset.
          </p>
        ) : null}
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 font-ui text-sm">
        <button
          type="button"
          disabled={current === 1}
          onClick={() => setPage(current - 1)}
          className="inline-flex h-9 items-center gap-1 border border-[#d1d8e6] px-3 font-bold text-[#0038a8] disabled:cursor-not-allowed disabled:opacity-50"
        >
          <ChevronLeft aria-hidden="true" className="size-4" /> Prev
        </button>
        <p className="text-[#5a5a58]">
          Page {current} of {pageCount}
        </p>
        <button
          type="button"
          disabled={current === pageCount}
          onClick={() => setPage(current + 1)}
          className="inline-flex h-9 items-center gap-1 border border-[#d1d8e6] px-3 font-bold text-[#0038a8] disabled:cursor-not-allowed disabled:opacity-50"
        >
          Next <ChevronRight aria-hidden="true" className="size-4" />
        </button>
      </div>
    </section>
  );
}

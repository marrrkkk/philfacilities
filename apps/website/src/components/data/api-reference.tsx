"use client";

import { useMemo, useState } from "react";
import { Check, Copy, ExternalLink, Search } from "lucide-react";

import { Button, buttonVariants } from "@/components/ui/button";
import { Input, Label, Select } from "@/components/ui/input";
import { API_ENDPOINT_FAMILIES, type ApiEndpoint } from "@/lib/api/api-endpoints";
import { cn } from "@/lib/utils";

export function CopyButton({
  value,
  label = "Copy",
}: {
  value: string;
  label?: string;
}) {
  const [state, setState] = useState<"idle" | "copied" | "error">("idle");

  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setState("copied");
    } catch {
      setState("error");
    }
  }

  return (
    <Button
      type="button"
      variant="outline"
      size="sm"
      onClick={copy}
      aria-label={`${label}: ${value}`}
    >
      {state === "copied" ? (
        <Check aria-hidden="true" />
      ) : (
        <Copy aria-hidden="true" />
      )}
      {/* Icon-only on small screens to save space; the button keeps its
          full aria-label above, and the icon swap still signals the result. */}
      <span className="hidden sm:inline">
        {state === "copied" ? "Copied" : state === "error" ? "Retry" : label}
      </span>
      <span className="sr-only" aria-live="polite">
        {state === "copied" ? "Copied to clipboard" : state === "error" ? "Copy failed" : ""}
      </span>
    </Button>
  );
}

export function ApiReference({
  base,
  endpoints,
}: {
  base: string;
  endpoints: ApiEndpoint[];
}) {
  const [query, setQuery] = useState("");
  const [family, setFamily] = useState("all");
  const [selectedPath, setSelectedPath] = useState(endpoints[0]?.path ?? "");

  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    return endpoints.filter(
      (endpoint) =>
        (family === "all" || endpoint.family === family) &&
        (!term ||
          endpoint.path.toLowerCase().includes(term) ||
          endpoint.description.toLowerCase().includes(term)),
    );
  }, [endpoints, family, query]);

  const grouped = useMemo(
    () =>
      API_ENDPOINT_FAMILIES.map((name) => ({
        name,
        items: filtered.filter((endpoint) => endpoint.family === name),
      })).filter((group) => group.items.length > 0),
    [filtered],
  );

  const selected = filtered.find((endpoint) => endpoint.path === selectedPath) ?? filtered[0] ?? null;
  const example = selected ? `curl "${base}${selected.example ?? selected.path}"` : "";

  return (
    <div className="mt-[20px] grid min-w-0 gap-x-[30px] gap-y-[20px] lg:grid-cols-[1.05fr_0.95fr]">
      <div className="min-w-0">
        <div className="grid gap-4 sm:grid-cols-[1fr_12rem]">
          <div>
            <Label htmlFor="endpoint-query">Find an endpoint</Label>
            <div className="relative">
              <Search
                aria-hidden="true"
                className="pointer-events-none absolute left-3 top-3 size-4 text-muted-foreground"
              />
              <Input
                id="endpoint-query"
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Path or description"
                className="pl-9"
              />
            </div>
          </div>
          <div>
            <Label htmlFor="endpoint-family">Family</Label>
            <Select
              id="endpoint-family"
              value={family}
              onChange={(event) => setFamily(event.target.value)}
            >
              <option value="all">All families</option>
              {API_ENDPOINT_FAMILIES.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </Select>
          </div>
        </div>
        <p aria-live="polite" className="mb-0 mt-[15px] font-sans text-base leading-[20px] text-[#484949]">
          {filtered.length} of {endpoints.length} endpoints
        </p>

        <div className="mt-[15px] max-h-[28rem] overflow-y-auto overscroll-contain sm:max-h-[34rem]">
          {grouped.length === 0 ? (
            <p className="border-b border-[#cecece] py-[15px] font-sans text-[19px] leading-[25px]">
              No endpoints match the current filters.
            </p>
          ) : (
            grouped.map((group) => (
              <div key={group.name}>
                <h3 className="sticky top-0 z-10 bg-white py-[10px] font-sans text-[19px] font-bold leading-[25px]">
                  {group.name}
                </h3>
                <ul className="m-0 p-0">
                  {group.items.map((endpoint) => {
                    const active = selected?.path === endpoint.path;
                    return (
                      <li key={endpoint.path} className="list-none border-b border-[#cecece]">
                        <button
                          type="button"
                          aria-pressed={active}
                          onClick={() => setSelectedPath(endpoint.path)}
                          className={cn(
                            "block w-full p-[10px] text-left hover:bg-[#f4f8fb]",
                            active && "bg-[#f4f8fb] shadow-[inset_5px_0_0_#1d70b8]",
                          )}
                        >
                          <span className="flex items-start gap-[15px]">
                            <span className="w-10 shrink-0 pt-[2px] font-sans text-base font-bold leading-[20px] text-[#1a65a6]">
                              GET
                            </span>
                            <span className="min-w-0">
                              <code className="block break-all font-mono text-base leading-[20px]">
                                {endpoint.path}
                              </code>
                              <span className="mt-[5px] block font-sans text-base leading-[20px] text-[#484949]">
                                {endpoint.description}
                              </span>
                            </span>
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))
          )}
        </div>
      </div>

      <div className="min-w-0 lg:sticky lg:top-24 lg:self-start">
        <h3 className="mb-[15px] break-all font-mono text-[19px] font-bold leading-[25px]">
          {selected?.path ?? "No endpoint selected"}
        </h3>
        {selected ? (
          <>
            <p className="mb-0 font-sans text-[19px] leading-[25px]">{selected.description}</p>
            <p className="eyebrow mb-[10px] mt-[20px]">Example request</p>
            <pre
              className="m-0 max-w-full overflow-x-auto border-l-[10px] border-[#cecece] bg-[#f3f3f3] p-[15px] font-mono text-base leading-[25px] text-[#0b0c0c]"
              role="region"
              aria-label="Example request"
              tabIndex={0}
            >
              <code>{example}</code>
            </pre>
            <div className="mt-[15px] flex flex-wrap items-center gap-[15px]">
              <CopyButton value={example} label="Copy curl" />
              {selected.example ? (
                <a
                  href={`${base}${selected.example}`}
                  target="_blank"
                  rel="noreferrer"
                  className={cn(buttonVariants({ variant: "outline" }))}
                >
                  Open request
                  <ExternalLink aria-hidden="true" className="size-4" />
                </a>
              ) : null}
              <a
                href={`${base}/docs`}
                target="_blank"
                rel="noreferrer"
                className="font-sans text-[19px] leading-[25px]"
              >
                Parameters in interactive docs
              </a>
            </div>
            <p className="mb-0 mt-[15px] border-t border-[#cecece] pt-[15px] font-sans text-base leading-[20px] text-[#484949]">
              Paths with braces need an id, code, or query value. Every response applies the same
              publication gate as the directory.
            </p>
          </>
        ) : (
          <p className="mb-0 font-sans text-[19px] leading-[25px]">
            Choose an endpoint from the list to see its example request.
          </p>
        )}
      </div>
    </div>
  );
}

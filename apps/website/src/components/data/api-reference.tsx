"use client";

import { useMemo, useState } from "react";
import { Check, Copy, ExternalLink, Search } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
      {state === "copied" ? "Copied" : state === "error" ? "Retry" : label}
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
    <div className="mt-5 grid min-w-0 gap-6 lg:grid-cols-[1.05fr_0.95fr]">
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
        <p aria-live="polite" className="mt-3 font-ui text-xs text-muted-foreground">
          {filtered.length} of {endpoints.length} endpoints
        </p>

        <div className="mt-3 max-h-[28rem] overflow-y-auto overscroll-contain border border-border bg-white sm:max-h-[34rem]">
          {grouped.length === 0 ? (
            <p className="p-4 font-sans text-sm text-muted-foreground">
              No endpoints match the current filters.
            </p>
          ) : (
            grouped.map((group) => (
              <div key={group.name}>
                <h3 className="sticky top-0 z-10 border-b border-border bg-secondary px-4 py-2 font-ui text-xs font-bold uppercase tracking-[0.08em] text-foreground">
                  {group.name}
                </h3>
                <ul>
                  {group.items.map((endpoint) => {
                    const active = selected?.path === endpoint.path;
                    return (
                      <li key={endpoint.path} className="border-b border-border last:border-b-0">
                        <button
                          type="button"
                          aria-pressed={active}
                          onClick={() => setSelectedPath(endpoint.path)}
                          className={cn(
                            "block w-full p-3 text-left hover:bg-secondary",
                            active && "bg-atlas-soft",
                          )}
                        >
                          <span className="flex items-start gap-3">
                            <Badge tone="muted" className="mt-0.5 shrink-0">
                              GET
                            </Badge>
                            <span className="min-w-0">
                              <code className="block break-all font-mono text-xs leading-relaxed text-foreground">
                                {endpoint.path}
                              </code>
                              <span className="mt-1 block font-sans text-xs leading-relaxed text-muted-foreground">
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

      <Card className="min-w-0 lg:sticky lg:top-24 lg:self-start">
        <CardHeader className="border-b border-border">
          <CardTitle className="break-all font-mono text-sm leading-relaxed">
            {selected?.path ?? "No endpoint selected"}
          </CardTitle>
        </CardHeader>
        <CardContent>
          {selected ? (
            <>
              <p className="font-sans text-sm leading-relaxed text-muted-foreground">
                {selected.description}
              </p>
              <p className="eyebrow mt-5">Example request</p>
              <pre
                className="mt-2 max-w-full overflow-x-auto border border-border bg-secondary p-3 font-mono text-xs leading-relaxed focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                role="region"
                aria-label="Example request"
                tabIndex={0}
              >
                <code>{example}</code>
              </pre>
              <div className="mt-3 flex flex-wrap gap-3">
                <CopyButton value={example} label="Copy curl" />
                {selected.example ? (
                  <a
                    href={`${base}${selected.example}`}
                    target="_blank"
                    rel="noreferrer"
                    className={cn(buttonVariants({ variant: "outline" }))}
                  >
                    Open request
                    <ExternalLink aria-hidden="true" />
                  </a>
                ) : null}
                <a
                  href={`${base}/docs`}
                  target="_blank"
                  rel="noreferrer"
                  className={cn(buttonVariants({ variant: "link" }))}
                >
                  Parameters in interactive docs
                </a>
              </div>
              <p className="mt-4 border-t border-border pt-4 font-sans text-xs leading-relaxed text-muted-foreground">
                Paths with braces need an id, code, or query value. Every response applies the same
                publication gate as the directory.
              </p>
            </>
          ) : (
            <p className="font-sans text-sm text-muted-foreground">
              Choose an endpoint from the list to see its example request.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

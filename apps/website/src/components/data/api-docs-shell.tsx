"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, ExternalLink, Search } from "lucide-react";

import { CopyButton } from "@/components/data/api-reference";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input, Label, Select } from "@/components/ui/input";
import { API_ENDPOINT_FAMILIES } from "@/lib/api/api-endpoints";
import { env } from "@/lib/env";
import { cn } from "@/lib/utils";

type Parameter = {
  name: string;
  in: string;
  required?: boolean;
  description?: string;
  schema?: { type?: string; default?: unknown };
};

type Operation = {
  summary?: string;
  description?: string;
  tags?: string[];
  parameters?: Parameter[];
  requestBody?: unknown;
};

type OpenApiDoc = { paths: Record<string, Record<string, Operation>> };

type Endpoint = {
  key: string;
  method: string;
  path: string;
  family: string;
  operation: Operation;
};

const METHODS = ["get", "post", "put", "patch", "delete"] as const;
const PROXY_BASE = env.browserApiBase || `${env.basePath}/api`;

const MCP_TOOLS: [string, string, string][] = [
  ["search_facilities", "Which published facilities match a name, place, type, or source?", "/v1/facilities"],
  ["get_facility", "Full detail for one UUID or slug.", "/v1/facilities/{facility_id}"],
  ["get_facility_provenance", "Which source records and field claims support a fact?", "…/sources, …/assertions"],
  ["find_nearby_facilities", "Which facilities are nearest to a point?", "/v1/facilities/nearby"],
  ["search_geographies", "What is the PSGC code for a place?", "/v1/geographies"],
  ["get_population", "What does the saved PSA snapshot say for a PSGC area?", "/v1/population"],
  ["get_sources", "What does a dataset cover, and under what rights?", "/v1/sources"],
  ["get_coverage", "What does the registry actually contain?", "/v1/coverage"],
  ["get_taxonomy", "Which filter codes are valid?", "/v1/taxonomy"],
  ["get_download_links", "Where are the public bulk exports?", "/v1/downloads/*"],
];

const STDIO_CONFIG = `{
  "mcpServers": {
    "philfacilities": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/philfacilities", "philfacilities-mcp"],
      "env": { "PHILFACILITIES_API_BASE_URL": "http://127.0.0.1:8010" }
    }
  }
}`;

const HTTP_CONFIG = `{
  "mcpServers": {
    "philfacilities": {
      "url": "https://mcp.example.org/mcp"
    }
  }
}`;

const ERROR_STATUSES: [string, string][] = [
  ["400", "Invalid filter or request parameter."],
  ["404", "No publication-approved resource with that identifier."],
  ["422", "One or more query parameters are invalid."],
  ["429", "Too many requests. Retry after the current window."],
  ["500", "An unexpected error occurred."],
];

type View = { kind: "overview" } | { kind: "mcp" } | { kind: "errors" } | { kind: "endpoint"; key: string };

function flatten(doc: OpenApiDoc): Endpoint[] {
  const endpoints: Endpoint[] = [];
  for (const [path, item] of Object.entries(doc.paths)) {
    for (const method of METHODS) {
      const operation = item[method];
      if (!operation) continue;
      endpoints.push({
        key: `${method} ${path}`,
        method: method.toUpperCase(),
        path,
        family: operation.tags?.[0] ?? "Other",
        operation,
      });
    }
  }
  const order = new Map(API_ENDPOINT_FAMILIES.map((name, index) => [name.toLowerCase(), index]));
  return endpoints.sort((a, b) => {
    const rank = (e: Endpoint) => order.get(e.family.toLowerCase()) ?? API_ENDPOINT_FAMILIES.length;
    return rank(a) - rank(b) || a.path.localeCompare(b.path);
  });
}

function buildUrl(endpoint: Endpoint, values: Record<string, string>): string {
  let url = endpoint.path;
  for (const param of endpoint.operation.parameters ?? []) {
    if (param.in === "path") {
      url = url.replace(`{${param.name}}`, encodeURIComponent(values[param.name]?.trim() || `{${param.name}}`));
    }
  }
  const query = new URLSearchParams();
  for (const param of endpoint.operation.parameters ?? []) {
    if (param.in !== "query") continue;
    const value = values[param.name]?.trim() ?? "";
    if (value) query.set(param.name, value);
  }
  const qs = query.toString();
  return `${PROXY_BASE}${url}${qs ? `?${qs}` : ""}`;
}

const codeBlockClass =
  "m-0 overflow-x-auto border-l-[10px] border-[#cecece] bg-[#f3f3f3] p-[15px] font-mono text-base leading-[25px] text-[#0b0c0c]";

export function ApiDocsShell({ openApiUrl }: { openApiUrl: string }) {
  const [doc, setDoc] = useState<OpenApiDoc | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [family, setFamily] = useState("all");
  const [view, setView] = useState<View>({ kind: "overview" });
  // Mobile only: the endpoint panel starts closed so the content leads;
  // the "Browse endpoints" bar above reopens it. Ignored at lg+, where the
  // sidebar is always visible.
  const [navOpen, setNavOpen] = useState(false);
  const mainRef = useRef<HTMLElement>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const [body, setBody] = useState("{}");
  const [sending, setSending] = useState(false);
  const [response, setResponse] = useState<{ status: number; text: string } | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetch(`${PROXY_BASE}/openapi.json`, { headers: { Accept: "application/json" } })
      .then(async (res) => {
        if (!res.ok) throw new Error(`The API returned ${res.status} for the OpenAPI document.`);
        return (await res.json()) as OpenApiDoc;
      })
      .then((parsed) => {
        if (!cancelled) setDoc(parsed);
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setLoadError(error instanceof Error ? error.message : "The OpenAPI document could not be loaded.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const endpoints = useMemo(() => (doc ? flatten(doc) : []), [doc]);
  const families = useMemo(() => [...new Set(endpoints.map((e) => e.family))], [endpoints]);
  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    return endpoints.filter(
      (e) =>
        (family === "all" || e.family === family) &&
        (!term ||
          e.path.toLowerCase().includes(term) ||
          (e.operation.summary ?? "").toLowerCase().includes(term) ||
          (e.operation.description ?? "").toLowerCase().includes(term)),
    );
  }, [endpoints, family, query]);
  const grouped = useMemo(
    () =>
      families
        .map((name) => ({ name, items: filtered.filter((e) => e.family === name) }))
        .filter((g) => g.items.length > 0),
    [families, filtered],
  );

  const selected =
    view.kind === "endpoint"
      ? (endpoints.find((e) => e.key === view.key) ?? null)
      : null;
  const params = selected?.operation.parameters ?? [];
  const url = selected ? buildUrl(selected, values) : "";
  const curl = selected
    ? `curl "${url}"${selected.method !== "GET" ? ` -H "Content-Type: application/json" -d '${body || "{}"}'` : ""}`
    : "";

  async function send() {
    if (!selected) return;
    setSending(true);
    setResponse(null);
    try {
      const init: RequestInit = { method: selected.method, headers: { Accept: "application/json" } };
      if (selected.method !== "GET") {
        init.headers = { ...init.headers, "Content-Type": "application/json" };
        init.body = body || "{}";
      }
      const res = await fetch(url, init);
      const text = await res.text();
      let pretty = text;
      try {
        pretty = JSON.stringify(JSON.parse(text), null, 2);
      } catch {
        // Non-JSON bodies show as received.
      }
      setResponse({
        status: res.status,
        text: pretty.length > 20000 ? `${pretty.slice(0, 20000)}\n… (truncated)` : pretty,
      });
    } catch (error) {
      setResponse({ status: 0, text: error instanceof Error ? error.message : "The request could not be sent." });
    } finally {
      setSending(false);
    }
  }

  function selectEndpoint(key: string) {
    setView({ kind: "endpoint", key });
    setResponse(null);
    setNavOpen(false);
  }

  // A new selection starts at the top of its content, not wherever the
  // previous page was scrolled to.
  useEffect(() => {
    mainRef.current?.scrollTo({ top: 0 });
  }, [view]);

  const currentLabel =
    view.kind === "overview"
      ? "Overview"
      : view.kind === "mcp"
        ? "MCP tools and setup"
        : view.kind === "errors"
          ? "Errors"
          : selected
            ? `${selected.method} ${selected.path}`
            : "Endpoint";

  const navItem = (
    label: string,
    active: boolean,
    onClick: () => void,
  ) => (
    <button
      type="button"
      onClick={() => {
        onClick();
        setNavOpen(false);
      }}
      aria-current={active ? "true" : undefined}
      className={cn(
        "block w-full whitespace-nowrap px-[15px] py-[10px] text-left font-sans text-base leading-[20px] text-[#0b0c0c] hover:bg-[#f4f8fb] lg:whitespace-normal",
        active && "bg-[#f4f8fb] font-bold shadow-[inset_5px_0_0_#1d70b8]",
      )}
    >
      {label}
    </button>
  );

  return (
    <div className="flex h-[100dvh] min-h-0 flex-col bg-white font-sans text-[#0b0c0c]">
      {/* Docs header bar */}
      <div className="bg-[#1d70b8] text-white">
        <div className="flex flex-wrap items-center gap-x-[16px] gap-y-[6px] px-[15px] py-[10px] sm:gap-x-[30px] sm:py-[12px] sm:px-[30px]">
          <Link href="/" className="flex shrink-0 items-center gap-[7px] text-white no-underline visited:text-white hover:text-white">
            <span aria-hidden="true" className="inline-flex h-[30px] w-[30px] shrink-0 items-center justify-center bg-white text-[15px] font-bold leading-none text-[#1d70b8]">
              PF
            </span>
            <span className="text-[20px] font-bold leading-none tracking-[-0.015em] sm:text-[24px]">
              PhilFacilities
            </span>
            <span className="ml-[10px] hidden text-[19px] leading-[25px] text-white/90 sm:inline">API docs</span>
          </Link>
          <nav aria-label="Docs" className="ml-auto flex flex-wrap items-center gap-x-[16px] gap-y-[6px] text-[15px] leading-[20px] sm:gap-x-[24px] sm:text-base">
            <Link href="/api" className="text-white no-underline visited:text-white hover:text-white hover:underline">
              API overview
            </Link>
            <Link href="/mcp" className="text-white no-underline visited:text-white hover:text-white hover:underline">
              MCP guide
            </Link>
            <Link href="/data/dictionary" className="text-white no-underline visited:text-white hover:text-white hover:underline">
              Data dictionary
            </Link>
            <a href={openApiUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-white no-underline visited:text-white hover:text-white hover:underline">
              OpenAPI JSON <ExternalLink aria-hidden="true" className="size-4" />
            </a>
          </nav>
        </div>
      </div>

      {/* Mobile navigation bar (lg:hidden): content leads, endpoints sit
          behind this toggle instead of taking the top ~40% of the screen
          above it. Always visible because it sits outside the scrollers. */}
      <div className="flex items-center gap-[15px] border-b border-[#cecece] bg-[#f4f8fb] px-[15px] py-[10px] lg:hidden">
        <p className="m-0 min-w-0 flex-1 truncate font-sans text-base font-bold leading-[20px]">
          {currentLabel}
        </p>
        <Button
          type="button"
          variant="outline"
          size="sm"
          aria-expanded={navOpen}
          aria-controls="docs-sidebar"
          onClick={() => setNavOpen((value) => !value)}
          className="shrink-0"
        >
          Browse endpoints
          <ChevronDown
            aria-hidden="true"
            className={cn("size-4 transition-transform", navOpen && "rotate-180")}
          />
        </Button>
      </div>

      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        {/* Sidebar / mobile endpoint panel */}
        <aside
          id="docs-sidebar"
          className={cn(
            "max-h-[55dvh] min-h-0 shrink-0 overflow-y-auto overscroll-contain border-b border-[#cecece] lg:h-full lg:max-h-none lg:w-[18rem] lg:border-b-0 lg:border-r",
            navOpen ? "block" : "hidden lg:block",
          )}
        >
          <div className="p-[15px]">
            <Label htmlFor="docs-query">Find an endpoint</Label>
            <div className="relative">
              <Search aria-hidden="true" className="pointer-events-none absolute left-3 top-3 size-4 text-[#484949]" />
              <Input
                id="docs-query"
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Path or description"
                className="pl-9"
              />
            </div>
            <div className="mt-[15px]">
              <Label htmlFor="docs-family">Family</Label>
              <Select id="docs-family" value={family} onChange={(event) => setFamily(event.target.value)}>
                <option value="all">All families</option>
                {families.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </Select>
            </div>
            <p aria-live="polite" className="mb-0 mt-[10px] text-base leading-[20px] text-[#484949]">
              {doc ? `${filtered.length} of ${endpoints.length} endpoints` : "Loading endpoints…"}
            </p>
          </div>

          <nav aria-label="Docs sections" className="px-[15px] pb-[15px]">
            {navItem("Overview", view.kind === "overview", () => setView({ kind: "overview" }))}
            {navItem("MCP tools and setup", view.kind === "mcp", () => setView({ kind: "mcp" }))}
            {navItem("Errors", view.kind === "errors", () => setView({ kind: "errors" }))}

            {loadError ? (
              <p className="px-[15px] py-[10px] text-base leading-[20px] text-[#0f385c]">{loadError}</p>
            ) : null}
            {grouped.map((group) => (
              <div key={group.name} className="mt-[15px]">
                <h3 className="px-[15px] pb-[5px] text-[19px] font-bold leading-[25px]">{group.name}</h3>
                {group.items.map((endpoint) => (
                  <button
                    key={endpoint.key}
                    type="button"
                    aria-current={selected?.key === endpoint.key ? "true" : undefined}
                    onClick={() => selectEndpoint(endpoint.key)}
                    className={cn(
                      "block w-full px-[15px] py-[10px] text-left hover:bg-[#f4f8fb]",
                      selected?.key === endpoint.key && "bg-[#f4f8fb] shadow-[inset_5px_0_0_#1d70b8]",
                    )}
                  >
                    <span className="block font-sans text-base font-bold leading-[20px] text-[#1a65a6]">
                      {endpoint.method}
                    </span>
                    <code className="mt-[2px] block break-all font-mono text-base leading-[20px]">
                      {endpoint.path}
                    </code>
                  </button>
                ))}
              </div>
            ))}
          </nav>
        </aside>

        {/* Main column */}
        <main ref={mainRef} className="min-w-0 flex-1 overflow-y-auto px-[15px] py-[30px] sm:px-[30px]" tabIndex={-1}>
          {view.kind === "overview" ? (
            <div className="max-w-3xl">
              <p className="eyebrow mb-[5px]">Overview</p>
              <h2 className="mb-[20px] font-sans text-[36px] font-bold leading-[40px]">Public read API</h2>
              <p className="mb-[20px] font-sans text-[24px] leading-[30px]">
                One read-only contract for published facility records, provenance, geography, quality
                and downloads. The website, map and MCP server all read from it.
              </p>
              <dl className="m-0 border-t border-[#cecece]">
                {[
                  ["Base URL", `${PROXY_BASE.replace("/facilities/api", "") || ""}/v1 (same-origin proxy in this site)`.trim()],
                  ["Authentication", "None for public reads."],
                  ["Rate limit", "Read endpoints are rate-limited; 429 responses carry Retry-After."],
                  ["Publication gate", "Only rights-cleared, publication-approved records are returned."],
                  ["Contract", "OpenAPI at /openapi.json. This page is generated from it."],
                ].map(([term, detail]) => (
                  <div key={term} className="flex flex-wrap gap-x-[20px] gap-y-[5px] border-b border-[#cecece] py-[10px]">
                    <dt className="w-full font-sans text-[19px] font-bold leading-[25px] sm:w-1/3">{term}</dt>
                    <dd className="m-0 min-w-0 flex-1 font-sans text-[19px] leading-[25px]">{detail}</dd>
                  </div>
                ))}
              </dl>
              <p className="mb-0 mt-[20px] font-sans text-[19px] leading-[25px]">
                Pick an endpoint to see its parameters, example request and a live
                response. MCP clients get the same records through the ten tools in the MCP section.
              </p>
            </div>
          ) : view.kind === "mcp" ? (
            <div className="max-w-4xl">
              <p className="eyebrow mb-[5px]">MCP</p>
              <h2 className="mb-[20px] font-sans text-[36px] font-bold leading-[40px]">MCP tools and setup</h2>
              <p className="mb-[20px] font-sans text-[19px] leading-[25px]">
                The Model Context Protocol server is a read-only adapter over this API. It has no
                database credentials and no second publication gate. The full guide is on the{" "}
                <Link href="/mcp">MCP page</Link>.
              </p>
              <h3 className="mb-[10px] font-sans text-[19px] font-bold leading-[25px]">Local (stdio)</h3>
              <pre role="region" aria-label="Local MCP client configuration" tabIndex={0} className={codeBlockClass}>
                <code>{STDIO_CONFIG}</code>
              </pre>
              <div className="mt-[15px]">
                <CopyButton value={STDIO_CONFIG} label="Copy JSON config" />
              </div>
              <h3 className="mb-[10px] mt-[30px] font-sans text-[19px] font-bold leading-[25px]">Hosted (Streamable HTTP)</h3>
              <pre role="region" aria-label="Hosted MCP client configuration" tabIndex={0} className={codeBlockClass}>
                <code>{HTTP_CONFIG}</code>
              </pre>
              <div className="mt-[15px]">
                <CopyButton value={HTTP_CONFIG} label="Copy JSON config" />
              </div>
              <h3 className="mb-[10px] mt-[30px] font-sans text-[19px] font-bold leading-[25px]">Tools</h3>
              <div role="region" aria-label="MCP tools" tabIndex={0} className="table-scroll">
                <table className="w-full border-collapse text-left font-sans">
                  <thead>
                    <tr>
                      <th scope="col">Tool</th>
                      <th scope="col">What it answers</th>
                      <th scope="col">API path</th>
                    </tr>
                  </thead>
                  <tbody>
                    {MCP_TOOLS.map(([name, question, path]) => (
                      <tr key={name} className="align-top">
                        <th scope="row" className="font-mono font-bold">{name}</th>
                        <td>{question}</td>
                        <td className="font-mono text-base leading-[20px] text-[#484949]">{path}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : view.kind === "errors" ? (
            <div className="max-w-3xl">
              <p className="eyebrow mb-[5px]">Errors</p>
              <h2 className="mb-[20px] font-sans text-[36px] font-bold leading-[40px]">Error responses</h2>
              <p className="mb-[20px] font-sans text-[19px] leading-[25px]">
                Every error uses the same flat body. SQL, paths, credentials and stack traces are
                never returned.
              </p>
              <pre role="region" aria-label="Error response example" tabIndex={0} className={codeBlockClass}>
                <code>{`{
  "code": "not_found",
  "message": "No publication-approved resource with that identifier.",
  "details": null,
  "request_id": "…"
}`}</code>
              </pre>
              <dl className="m-0 mt-[20px] border-t border-[#cecece]">
                {ERROR_STATUSES.map(([status, meaning]) => (
                  <div key={status} className="flex flex-wrap gap-x-[20px] gap-y-[5px] border-b border-[#cecece] py-[10px]">
                    <dt className="w-full font-sans text-[19px] font-bold leading-[25px] sm:w-1/3">{status}</dt>
                    <dd className="m-0 min-w-0 flex-1 font-sans text-[19px] leading-[25px]">{meaning}</dd>
                  </div>
                ))}
              </dl>
            </div>
          ) : selected ? (
            <div className="max-w-4xl">
              <p className="eyebrow mb-[5px]">
                {selected.family} — <span className="text-[#1a65a6]">{selected.method}</span>
              </p>
              <h2 className="mb-[15px] break-all font-mono text-[28px] font-bold leading-[35px]">
                {selected.path}
              </h2>
              {selected.operation.description ? (
                <p className="mb-0 whitespace-pre-line font-sans text-[19px] leading-[25px]">
                  {selected.operation.description}
                </p>
              ) : null}

              {params.length > 0 ? (
                <div className="mt-[30px]">
                  <h3 className="mb-[10px] font-sans text-[19px] font-bold leading-[25px]">Parameters</h3>
                  <div role="region" aria-label="Endpoint parameters" tabIndex={0} className="table-scroll">
                    <table className="w-full border-collapse text-left font-sans">
                      <thead>
                        <tr>
                          <th scope="col">Name</th>
                          <th scope="col">In</th>
                          <th scope="col">Required</th>
                          <th scope="col">Description</th>
                        </tr>
                      </thead>
                      <tbody>
                        {params.map((param) => (
                          <tr key={`${param.in}-${param.name}`} className="align-top">
                            <th scope="row" className="font-mono">{param.name}</th>
                            <td>{param.in}</td>
                            <td>{param.required ? "Yes" : "No"}</td>
                            <td className="text-[#484949]">{param.description ?? "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <div className="mt-[20px] grid gap-[15px] sm:grid-cols-2">
                    {params.map((param) => (
                      <div key={`field-${param.in}-${param.name}`}>
                        <Label htmlFor={`param-${param.name}`}>
                          {param.name}
                          {param.required ? " (required)" : ""}
                        </Label>
                        <Input
                          id={`param-${param.name}`}
                          value={values[param.name] ?? ""}
                          placeholder={param.in === "path" ? "Path value" : param.schema?.type ?? "Value"}
                          onChange={(event) => setValues((prev) => ({ ...prev, [param.name]: event.target.value }))}
                        />
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}

              {selected.operation.requestBody ? (
                <div className="mt-[20px]">
                  <Label htmlFor="docs-body">Request body (JSON)</Label>
                  <textarea
                    id="docs-body"
                    value={body}
                    onChange={(event) => setBody(event.target.value)}
                    rows={6}
                    className="w-full border-2 border-[#0b0c0c] bg-white p-[10px] font-mono text-base leading-[25px] focus-visible:shadow-[inset_0_0_0_2px_#0b0c0c] focus-visible:outline-[3px] focus-visible:outline-[#1d70b8]"
                  />
                </div>
              ) : null}

              <h3 className="mb-[10px] mt-[30px] font-sans text-[19px] font-bold leading-[25px]">Example request</h3>
              <pre role="region" aria-label="Example request" tabIndex={0} className={codeBlockClass}>
                <code>{curl}</code>
              </pre>
              <div className="mt-[15px] flex flex-wrap items-center gap-[15px]">
                <Button type="button" onClick={send} disabled={sending}>
                  {sending ? "Sending…" : "Send request"}
                </Button>
                <CopyButton value={curl} label="Copy curl" />
              </div>

              {response ? (
                <div className="mt-[30px]">
                  <h3 className="mb-[10px] font-sans text-[19px] font-bold leading-[25px]">
                    Response — {response.status === 0 ? "request failed" : `HTTP ${response.status}`}
                  </h3>
                  <pre
                    role="region"
                    aria-label="Response body"
                    tabIndex={0}
                    className="m-0 max-h-[24rem] overflow-auto border-l-[10px] border-[#cecece] bg-[#f3f3f3] p-[15px] font-mono text-base leading-[25px] text-[#0b0c0c]"
                  >
                    <code>{response.text}</code>
                  </pre>
                </div>
              ) : null}
            </div>
          ) : (
            <Alert tone="info">
              <AlertTitle>Loading endpoints</AlertTitle>
              <AlertDescription>The OpenAPI document is still loading.</AlertDescription>
            </Alert>
          )}
        </main>
      </div>
    </div>
  );
}

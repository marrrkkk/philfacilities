import type { Metadata } from "next";

import { ApiDocsShell } from "@/components/data/api-docs-shell";
import { apiBaseUrl } from "@/lib/api";

export const metadata: Metadata = {
  title: "API docs",
  description:
    "Interactive reference for the PhilFacilities public API and MCP server: endpoint explorer, parameters, live requests, MCP tools and setup.",
};

/**
 * Standalone docs application with its own layout (the root Chrome hides the
 * site header, phase banner and footer on this route). Everything — REST
 * endpoints from /openapi.json, MCP tools and setup, error shapes — lives in
 * the one page, like the Scalar reference it replaces.
 */
export default function ApiDocsPage() {
  return (
    <div className="h-full min-h-0">
      <ApiDocsShell openApiUrl={`${apiBaseUrl()}/openapi.json`} />
    </div>
  );
}

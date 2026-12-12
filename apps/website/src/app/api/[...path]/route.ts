import { env } from "@/lib/env";

export const dynamic = "force-dynamic";

const SERVER_API_BASE = (
  env.apiBaseUrl ??
  env.publicApiUrl ??
  "http://127.0.0.1:8010"
).replace(/\/+$/, "");

// Same-origin proxy for browser API calls. next.config.ts carries an
// equivalent external rewrite for the Next.js server; this handler keeps
// the proxy working on runtimes that do not apply that rewrite (the
// Cloudflare Worker build), so browser code never depends on CORS.
async function proxy(
  request: Request,
  ctx: { params: Promise<{ path: string[] }> },
): Promise<Response> {
  const { path } = await ctx.params;
  const url = new URL(request.url);
  const target = `${SERVER_API_BASE}/${path.join("/")}${url.search}`;

  const headers = new Headers(request.headers);
  headers.delete("host");

  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  const upstream = await fetch(target, {
    method: request.method,
    headers,
    body: hasBody ? await request.arrayBuffer() : undefined,
    redirect: "manual",
  });

  return new Response(request.method === "HEAD" ? null : upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: upstream.headers,
  });
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
export const HEAD = proxy;
export const OPTIONS = proxy;

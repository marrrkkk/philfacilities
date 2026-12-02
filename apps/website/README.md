# apps/website

Next.js App Router client for the public facility directory, atlas, facility profiles, and data pages. It is a read-only client of the public API; it has no Python or database dependency.

## Entry points

- `pnpm --filter @philfacilities/website dev` (port 3000, served under `/facilities`)
- `pnpm --filter @philfacilities/website build` / `start`
- `pnpm --filter @philfacilities/website test:e2e` (Playwright)

## Layout

- `src/app/` — routes only
- `src/components/<feature>/` — feature components (`ui/` holds generic primitives)
- `src/lib/api/` — base URL, endpoint builders, query helpers; no component builds a URL by hand
- `src/lib/format/` — display formatting
- `e2e/` — Playwright specs

## Rules

- Consume the public API through `@philfacilities/api-client` types.
- Never import a Python package, a database driver, or ingestion internals.
- The public base path stays `/facilities`; env values are read in `src/lib/env.ts` and Next.js config only.

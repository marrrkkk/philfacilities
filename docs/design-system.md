# Design system

> **Reference**: https://design-system.service.gov.uk/ and GOV.UK Frontend 6.6.0 source (`alphagov/govuk-frontend`, MIT)
> **Implementation**: `apps/website/src/app/globals.css`, `apps/website/src/components/`
> **See also**: [Web app](web.md) · [Contributing](contributing.md)

PhilFacilities uses the **GOV.UK Design System** visual language — layout, colour, components, focus states and motion (type follows BetterGov.ph: Figtree, Inter, JetBrains Mono) — converted to shadcn/ui primitives styled with Tailwind. GOV.UK Frontend classes are never copied into markup; the values are translated into the existing token names in `globals.css`.

PhilFacilities is not a GOV.UK service and is not hosted on a gov.uk domain. Per GOV.UK guidance for services outside the GOV.UK proposition, it uses the **generic header** pattern (its own PF mark and wordmark, no crown, no GOV.UK logotype) and says so in the phase banner. The product layout stays a task-oriented directory, map and facility profile; wide data surfaces (map, tables) exceed the 1020px content width where the task requires it.

## 1. Mandatory rule

Before production UI work that depends on a GOV.UK value, inspect the live reference or the GOV.UK Frontend source and record the value here. Do not guess tokens from memory or screenshots. The current values were measured from GOV.UK Frontend 6.6.0 SCSS (`dist/govuk/`) and computed styles on design-system.service.gov.uk.

## 2. Fonts

| Role | Family | Implementation |
|---|---|---|
| Headings, navigation, figures | Figtree (600/700/800) | `@font-face` in `app/globals.css`; woff2 files self-hosted in `apps/website/public/fonts/` (Fontsource builds, SIL OFL) |
| Body and interface | Inter (400/500/600/700, italic 400) | same |
| Metadata and code labels | JetBrains Mono (400/500) | same |

The families follow the BetterGov.ph type system (data.bettergov.ph): Figtree speaks, Inter works, JetBrains Mono labels metadata only, never sentences. Faces use `font-display: swap`. Fallback stacks are `arial, sans-serif` (text) and `ui-monospace, monospace` (mono).

## 3. Colour tokens

Implemented in `apps/website/src/app/globals.css` from GOV.UK Frontend functional colours and the refreshed web palette. Legacy token names are kept so existing component classes inherit GOV.UK values.

| Token | Value | GOV.UK meaning |
|---|---|---|
| `--background` | `#ffffff` | body background |
| `--foreground` / `--ink` | `#0b0c0c` | text |
| `--primary` | `#1a65a6` | link (blue shade-10) |
| `--primary-hover` | `#0f385c` | link hover (blue shade-50) |
| `--blue` / `--header-background` | `#1d70b8` | brand |
| `--blue-dark` | `#0f385c` | brand shade-50 |
| `--secondary` / `--muted` | `#f3f3f3` | black tint-95 surface |
| `--muted-foreground` | `#484949` | secondary text (black tint-25) |
| `--accent` | `#d2e2f1` | pale-blue highlight (blue tint-80) |
| `--sun` / `--ring` | `#1d70b8` | brand blue (focus, tags) |
| `--border` / `--line-mid` | `#cecece` | border (black tint-80) |
| `--input` | `#0b0c0c` | input border |
| `--destructive` | `#ca3535` | error (red) |
| `--success` | `#1d70b8` | success / default button (brand blue) |
| `--surface-soft` | `#f4f8fb` | surface / template background (blue tint-95) |
| `--selection` | `#d2e2f1` | blue tint-80 |

Visited links are `#54319f` (purple). Do not introduce a second palette.

The interactive API docs live in the website at `/api/docs` and use these same tokens directly. Map/atlas canvas colours live in `apps/website/src/lib/atlas-colors.ts` and follow the same palette.

## 4. Typography

GOV.UK type scale (large screens ≥641px / small screens), retained sizes set in Figtree/Inter:

| Style | Large | Small | Use |
|---|---|---|---|
| heading-xl | 48 / 50 bold | 32 / 35 bold | `h1` page titles (set globally in `globals.css`) |
| heading-l | 36 / 40 bold | 27 / 30 bold | section headings |
| heading-m | 24 / 30 bold | 21 / 25 bold | card and panel titles |
| heading-s | 19 / 25 bold | 19 / 25 bold | sub-headings |
| body-l | 24 / 30 | 21 / 25 | lead paragraphs |
| body | 19 / 25 | 19 / 25 | default body text (`body` in `globals.css`) |
| body-s | 16 / 20 | 16 / 20 | small text, captions |
| caption | 19 / 25 secondary text | same | `.eyebrow` equivalent |

Headings are bold with normal letter-spacing in Figtree; body text is Inter. Do not introduce additional text faces or tight tracking.

## 5. Geometry and layout

| Token / element | Value |
|---|---|
| Content width | 1440px (`.container-page`: 15px side margins, 30px from 641px). GOV.UK's default is 1020px; PhilFacilities widens it because the directory, tables and profile panels need the room |
| Main wrapper | 20px vertical padding on small screens, 40px from 641px |
| Radius | `0` everywhere except tags (`1px`) |
| Button | 16px regular / 20px leading, padding 8px top / 7px bottom / 10px sides, 2px transparent border, `0 2px 0` shade shadow; pressed shifts down 2px |
| Input / select | 40px tall, 2px black border, 5px padding |
| Header block | brand blue, 16px top / 12px bottom logo padding, 31px wordmark |
| Footer | tint-95 surface, 10px brand-blue top border, 40px top / 25px bottom padding |
| Breakpoints | tablet 641px, desktop 769px; header navigation collapses to a Menu toggle below 1025px (logo + 7 links needs the row) |

Two-thirds / two-thirds-and-one-third columns are the default text layouts. Keep square corners and 1px rules; the only shadows are the button edge and the focus double-shadow.

## 6. Header and footer

`apps/website/src/components/layout/site-header.tsx` is a single brand-blue bar in the GOV.UK refreshed-header style: original PF mark and wordmark at left, white navigation items at right on the same row (Directory, Map, Data & Sources, Methodology, API, MCP, About; active item underlined with a 5px white rule, left rule on small screens). It sticks to the top on scroll. Below 1025px a bold Menu toggle with `aria-expanded`/`aria-controls` collapses the list; Escape closes and returns focus, and choosing a destination (or any route change, since the header stays mounted across soft navigations) closes the menu so it never reopens over the new page. A phase banner (`phase-banner.tsx`) sits under the header on every page: the tag and its line flow inline, so on narrow screens the text wraps full-width under the tag instead of being squeezed into a tall column beside it.

`site-footer.tsx` follows the GOV.UK footer: blue top rule, tint-95 surface, ruled group headings, default link styling, licence meta row.

Do not replace the global header with a dashboard sidebar. A directory filter sidebar is a page-level control, not global navigation.

## 7. Components

shadcn/ui primitives in `apps/website/src/components/ui/` keep accessible behaviour, then apply GOV.UK visuals:

| Component | GOV.UK equivalent | Rule |
|---|---|---|
| Button | Button | Blue default (`#1d70b8`, hover `#16548a`, shadow `#0f385c`); `blue` = same brand blue, `outline` = secondary grey, `destructive` = dark-blue shade, `light` = inverse white; blue focus. `CopyButton` (`components/data/api-reference.tsx`) hides its visible label below `sm` (icon only, to save space) while keeping the full `aria-label` and the `Copied`/`Retry` icon swap |
| Input / Select / Label | Text input / Select / Label | 40px, 2px black border, point 19; label regular (not uppercase) |
| Badge | Tag | Uppercase point 19, shade-50 on tint-80 per tone, 1px radius, no border |
| Card | Panel | White, 1px `#cecece` rule, no shadow; title heading-m |
| Alert | Notification banner / Inset text / Error summary | info/success = 5px banner border, warning = inset text, danger = error summary with `role="alert"` |
| Breadcrumbs / BackLink / Pagination | Breadcrumbs / Back link / Pagination | 14px breadcrumbs with `›`; back link 16px; pagination top-ruled point 19 |
| PhaseBanner | Phase banner | Yellow tag + one status line under the header |
| Table regions (`.table-scroll`) | Table | Point 19 cells, bold headers, 1px row rules, keyboard-focusable scroll region |
| DataRow (`facility-doc.tsx`) | Summary list | Label/value rows with bottom rules at point 19 |

Do not use default shadcn styling where it diverges from GOV.UK, especially radius, shadows, control height and uppercase labels.

## 8. Motion

GOV.UK interfaces are almost static: buttons shift 2px when pressed, details/accordion markers rotate, and nothing animates on page load. Keep transitions to those states plus the atlas scene's own (facility-map) animation, and keep the global `prefers-reduced-motion: reduce` kill-switch.

## 9. Accessibility

WCAG 2.2 AA target, following GOV.UK Frontend focus states:

- Links/buttons: focused-text in the product palette — 3px transparent outline, `#1d70b8` fill, white text, shadow `0 -2px #1d70b8, 0 4px #0b0c0c`, no underline. (GOV.UK uses yellow here; PhilFacilities restricts hues to blue + neutrals, so the fill is brand blue with white text — still AA and never colour-alone.)
- Inputs/selects/textareas: `govuk-focused-form-input` shape — 3px `#1d70b8` outline, inset 2px black shadow.
- Scrollable table regions: `govuk-focused-box` shape — blue/black double ring.
- Skip link appears on focus as the blue focused-text state and moves focus to `#main-content`.
- Keyboard-operable header menu with Escape and focus return; labelled controls; `aria-hidden` decorative icons; text alternative for map results; no colour-only precision/quality/status.
- Link colours: `#1a65a6` default, `#54319f` visited, `#0f385c` hover (3px underline), black active — underlined by default so links never rely on colour alone.

Contrast: white on `#1d70b8`, black on `#d2e2f1`, and `#1a65a6` on white all pass AA for normal text. The palette contains no green, red or yellow hues; meaning is never carried by colour alone (labels, borders and text differ too).

## 10. Deliberate deviations

| GOV.UK pattern | PhilFacilities | Reason |
|---|---|---|
| GOV.UK header (crown + logotype) | Generic header with PF mark/wordmark | Not hosted on a gov.uk domain; GOV.UK guidance forbids the GOV.UK header elsewhere |
| Phase banner "Beta" tag | "Open data" tag + independence line | No UK-government service phases exist to advertise |
| 1020px content width | 1440px container everywhere; map/atlas stays full-bleed | GOV.UK allows a wider container than the 1020px default when content requires it; the data-dense directory, tables and profiles were cramped at 1020px |
| GOV.UK footer crest/copyright | Licence meta text | No Crown copyright applies to this service |
| Serif-free marketing sections | Task pages keep dense data tables at point 19 inside scroll regions | Data legibility; tables remain keyboard-scrollable |

The previous BetterGov-measured theme is preserved as dated evidence under [`docs/design-audit/`](design-audit/); it no longer describes the implementation.

## 11. Changing the design

1. Re-inspect the GOV.UK reference or Frontend source if the change depends on a value.
2. Change tokens in `apps/website/src/app/globals.css` (and `atlas-colors.ts` if it uses the value), not ad hoc component colours.
3. Update the relevant primitive or layout.
4. Run `pnpm lint`, `pnpm typecheck`, `pnpm build`, `pnpm --filter @philfacilities/website test:e2e`, `capture:responsive`, and `check:responsive`.

The E2E suite checks the GOV.UK focus state, header geometry, font stacks (Inter body, Figtree headings), button shadow, mobile navigation, accessibility, CSP, and precision labels. A visual change that breaks those assertions is not complete.

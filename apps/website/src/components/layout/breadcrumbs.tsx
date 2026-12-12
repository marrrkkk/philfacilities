import Link from "next/link";
import { ChevronLeft } from "lucide-react";

/**
 * GOV.UK breadcrumbs: 14px text links in the text colour with a "›"
 * separator, current item unlinked. Margin follows the GOV.UK spacing scale.
 */
export function Breadcrumbs({ items }: { items: { href?: string; label: string }[] }) {
  return (
    <nav aria-label="Breadcrumb" className="mb-[10px] mt-[15px]">
      <ol className="m-0 flex flex-wrap items-center gap-x-[10px] gap-y-[5px] p-0 font-sans text-sm leading-[20px]">
        <li>
          <Link href="/" className="text-[#0b0c0c] visited:text-[#0b0c0c]">
            Home
          </Link>
        </li>
        {items.map((item) => (
          <li key={`${item.href ?? "current"}-${item.label}`} className="flex items-center gap-x-[10px]">
            <span aria-hidden="true" className="text-[#0b0c0c]">
              ›
            </span>
            {item.href ? (
              <Link href={item.href} className="text-[#0b0c0c] visited:text-[#0b0c0c]">
                {item.label}
              </Link>
            ) : (
              <span aria-current="page" className="text-[#0b0c0c]">
                {item.label}
              </span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}

/** GOV.UK back link: 16px text link with a left chevron, placed above the heading. */
export function BackLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link
      href={href}
      className="mb-[10px] mt-[15px] inline-flex items-center gap-1 font-sans text-base leading-[20px] text-[#0b0c0c] visited:text-[#0b0c0c]"
    >
      <ChevronLeft aria-hidden="true" className="-ml-1 size-4" />
      {children}
    </Link>
  );
}

/**
 * GOV.UK pagination pattern for the cursor-based directory: a top rule with
 * the next-page link aligned right, point 19 underlined.
 */
export function Pagination({
  nextCursor,
  basePath,
  params,
}: {
  nextCursor: string | null | undefined;
  basePath: string;
  params: Record<string, string | undefined>;
}) {
  if (!nextCursor) return null;
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value) query.set(key, value);
  }
  query.set("cursor", nextCursor);
  return (
    <nav aria-label="Pagination" className="mt-[30px] flex justify-end border-t border-[#cecece] pt-[15px]">
      <Link
        href={`${basePath}?${query.toString()}`}
        className="font-sans text-[19px] font-bold leading-[25px]"
      >
        Load next page
        <span aria-hidden="true"> ›</span>
      </Link>
    </nav>
  );
}

/** GOV.UK inset text used as the empty state: 10px grey left rule. */
export function EmptyState({
  title,
  children,
}: {
  title: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="border-l-[10px] border-[#cecece] p-[15px]">
      <p className="m-0 font-sans text-[24px] font-bold leading-[30px]">{title}</p>
      <div className="mt-[5px] max-w-xl font-sans text-[19px] leading-[25px] text-[#0b0c0c]">
        {children}
      </div>
    </div>
  );
}

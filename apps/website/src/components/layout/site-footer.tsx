import Link from "next/link";

import { correctionIssueUrl } from "@/lib/correction";
import { env } from "@/lib/env";

const groups = [
  {
    title: "Explore",
    links: [
      { href: "/directory", label: "Facility directory" },
      { href: "/saved", label: "Saved facilities" },
      { href: "/map", label: "3D, 2D & satellite map" },
      { href: "/data", label: "Data & sources" },
      ...(env.statusUrl ? [{ href: env.statusUrl, label: "Status" }] : []),
    ],
  },
  {
    title: "Developers",
    links: [
      { href: "/api", label: "API overview" },
      { href: "/mcp", label: "MCP server" },
      { href: "/api#examples", label: "Request examples" },
      { href: "/data/dictionary", label: "Data dictionary" },
      { href: "/data", label: "Dataset catalogue" },
    ],
  },
  {
    title: "Project",
    links: [
      { href: "/about", label: "About & governance" },
      { href: correctionIssueUrl(), label: "Report a correction" },
      { href: "/about#licensing", label: "Licensing" },
    ],
  },
];

/**
 * GOV.UK footer translated to Tailwind: tint-95 surface, 10px brand-blue top
 * rule, section headings underlined with the surface border colour, and
 * default GOV.UK link styling throughout.
 */
export function SiteFooter() {
  return (
    <footer className="mt-auto border-t-[10px] border-[#1d70b8] bg-[#f4f8fb] font-sans text-[19px] leading-[25px] text-[#0b0c0c]">
      <div className="container-page pb-[25px] pt-[40px]">
        <div className="grid gap-10 lg:grid-cols-[1.6fr_1fr_1fr_1fr]">
          <div>
            <p className="m-0 text-[19px] font-bold">PhilFacilities</p>
            <p className="mb-0 mt-[15px] max-w-sm text-[19px] leading-[25px]">
              An open, source-linked registry of Philippine schools and health facilities. Canonical
              records keep their source evidence, reference periods, and quality caveats attached.
            </p>
            <p className="mb-0 mt-[15px] max-w-sm text-base leading-[20px] text-[#484949]">
              Coverage is partial and source-specific. Check each record&apos;s provenance and
              publication status. A crowd-sourced or generated record is never an official
              government record.
            </p>
          </div>
          {groups.map((group) => (
            <nav key={group.title} aria-label={group.title}>
              <h2 className="mb-[20px] border-b border-[#8eb8dc] pb-[15px] text-[19px] font-bold leading-[25px]">
                {group.title}
              </h2>
              <ul className="m-0 list-none p-0">
                {group.links.map((link) => (
                  <li key={link.href} className="mb-[15px] last:mb-0">
                    <Link href={link.href}>{link.label}</Link>
                  </li>
                ))}
              </ul>
            </nav>
          ))}
        </div>

        <hr className="mx-0 mb-[40px] mt-[40px] border-0 border-b border-[#8eb8dc]" />
        <div className="flex flex-wrap items-end gap-x-[30px] gap-y-[10px] text-base leading-[20px]">
          <p className="m-0 flex-1 basis-[320px]">
            Code licensed Apache-2.0. Data rights vary by source and release.
          </p>
          <p className="m-0">Built as reusable public data infrastructure. Independent of any agency.</p>
        </div>
      </div>
    </footer>
  );
}

import type { Metadata } from "next";
import Link from "next/link";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { EMERGENCY_HOTLINES, EMERGENCY_TOPICS } from "@/lib/emergencies";

export const metadata: Metadata = {
  title: "Emergency first aid & where to go",
  description:
    "Step-by-step first aid for animal bites, snakebite, chest pain and stroke signs, linked to Philippine facilities that publish an exact match. If this is an emergency, call 911.",
};

export default function EmergencyIndexPage() {
  return (
    <div className="container-page py-10">
      <Breadcrumbs items={[{ label: "Emergency" }]} />
      <header className="max-w-3xl">
        <p className="eyebrow mb-[5px]">First aid, then the right facility</p>
        <h1 className="font-display text-4xl font-extrabold tracking-tight sm:text-5xl">
          Emergency first aid &amp; where to go
        </h1>
        <p className="mb-0 mt-[10px] font-sans text-[19px] leading-[25px]">
          Step-by-step first aid for common Philippine emergencies, linked directly to
          facilities whose published records match what you need. In a life-threatening
          emergency, call 911 first — these pages do not replace emergency services or
          medical advice.
        </p>
      </header>

      <section aria-label="Emergency hotlines" className="mt-[30px] max-w-3xl">
        <h2 className="mb-[10px] font-sans text-[24px] font-bold leading-[30px]">Call now</h2>
        <ul className="m-0 flex list-none flex-wrap gap-[10px] p-0">
          {EMERGENCY_HOTLINES.map((hotline) => (
            <li key={hotline.number}>
              <a
                href={hotline.href}
                className="inline-block border border-[#505a5f] bg-white px-[12px] py-[6px] font-sans text-[19px] leading-[25px] text-[#0b0c0c] no-underline visited:text-[#0b0c0c] hover:bg-[#f3f2f1] hover:underline"
              >
                {hotline.label}: <strong>{hotline.number}</strong>
              </a>
            </li>
          ))}
        </ul>
      </section>

      <section aria-label="Emergency topics" className="mt-[40px]">
        <h2 className="mb-[20px] font-sans text-[24px] font-bold leading-[30px]">Emergency topics</h2>
        <div className="grid gap-x-[30px] gap-y-[30px] md:grid-cols-3">
          {EMERGENCY_TOPICS.map((topic) => (
            <div key={topic.slug} className="border-t-2 border-[#0b0c0c] pt-[10px]">
              <p className="mb-[5px] font-sans text-base font-bold uppercase leading-[20px] text-[#505a5f]">
                {topic.severity === "critical" ? "Critical" : "Urgent"}
              </p>
              <h3 className="mb-[10px] font-sans text-[24px] font-bold leading-[30px]">
                <Link href={`/emergency/${topic.slug}`}>{topic.title}</Link>
              </h3>
              <p className="mb-0 font-sans text-[19px] leading-[25px]">{topic.summary}</p>
            </div>
          ))}
        </div>
      </section>

      <p className="mt-[40px] max-w-3xl font-sans text-base leading-[20px] text-[#484949]">
        Content sourced from WHO guidance (linked on each topic page); sources checked
        2026-12-16. Specialist review pending — treat as first-aid information, not
        medical advice.
      </p>
    </div>
  );
}

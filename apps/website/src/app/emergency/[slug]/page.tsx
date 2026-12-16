import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { buttonVariants } from "@/components/ui/button";
import { EMERGENCY_HOTLINES, EMERGENCY_TOPICS, getEmergencyTopic } from "@/lib/emergencies";
import { cn } from "@/lib/utils";

type Params = Promise<{ slug: string }>;

export function generateStaticParams() {
  return EMERGENCY_TOPICS.map((topic) => ({ slug: topic.slug }));
}

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const topic = getEmergencyTopic((await params).slug);
  if (!topic) return { title: "Emergency topic not found" };
  return {
    title: `${topic.title} — first aid & where to go`,
    description: topic.summary,
  };
}

export default async function EmergencyTopicPage({ params }: { params: Params }) {
  const topic = getEmergencyTopic((await params).slug);
  if (!topic) notFound();

  return (
    <div className="container-page py-10">
      <Breadcrumbs
        items={[{ href: "/emergency", label: "Emergency" }, { label: topic.title }]}
      />
      <header className="max-w-3xl">
        <p className="eyebrow mb-[5px]">
          {topic.severity === "critical" ? "Critical" : "Urgent"} — act now
        </p>
        <h1 className="font-display text-4xl font-extrabold tracking-tight sm:text-5xl">
          {topic.title}
        </h1>
        <p className="mb-0 mt-[10px] font-sans text-[19px] leading-[25px]">{topic.summary}</p>
      </header>

      <section aria-label="Emergency hotlines" className="mt-[30px] max-w-3xl">
        <ul className="m-0 flex list-none flex-wrap gap-[10px] p-0">
          {EMERGENCY_HOTLINES.slice(0, 2).map((hotline) => (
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

      {topic.notRecordedNote ? (
        <Alert tone="warning" className="mt-[30px] max-w-3xl">
          <AlertTitle>Not recorded in this registry</AlertTitle>
          <AlertDescription>{topic.notRecordedNote}</AlertDescription>
        </Alert>
      ) : null}

      <section aria-label="Immediate first aid steps" className="mt-[30px] max-w-3xl">
        <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">
          Immediate first aid steps
        </h2>
        <ol className="m-0 list-none p-0">
          {topic.steps.map((step, index) => (
            <li key={index} className="flex gap-[15px] border-b border-[#cecece] py-[15px]">
              <span
                aria-hidden="true"
                className="flex h-[30px] w-[30px] shrink-0 items-center justify-center rounded-full bg-[#1d70b8] font-sans text-[19px] font-bold leading-[25px] text-white"
              >
                {index + 1}
              </span>
              <div>
                <p className="m-0 font-sans text-[19px] leading-[25px]">{step.text}</p>
                <p className="mb-0 mt-[5px] font-sans text-base leading-[20px]">
                  <a href={step.sourceUrl} target="_blank" rel="noreferrer">
                    Source: official guidance
                  </a>
                </p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section aria-label="Find a capable facility" className="mt-[30px] max-w-3xl">
        <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">
          Find a capable facility
        </h2>
        <p className="mb-[15px] font-sans text-[19px] leading-[25px]">
          These links open published records that match the need above. A registry listing
          does not confirm a facility is open now — call ahead.
        </p>
        <div className="flex flex-wrap gap-[15px]">
          <Link href={topic.capabilityCta.href} className={cn(buttonVariants({ variant: "primary" }))}>
            {topic.capabilityCta.label}
          </Link>
          <Link
            href={topic.capabilityCta.href.replace("/directory", "/map")}
            className={cn(buttonVariants({ variant: "outline" }))}
          >
            Show on map
          </Link>
        </div>
      </section>

      <p className="mt-[40px] max-w-3xl font-sans text-base leading-[20px] text-[#484949]">
        Content sourced from{" "}
        <a href={topic.sourceUrl} target="_blank" rel="noreferrer">
          official guidance
        </a>
        ; sources checked 2026-12-16. Specialist review pending — first-aid information,
        not medical advice.
      </p>
    </div>
  );
}

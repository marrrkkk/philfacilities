import type { Metadata } from "next";
import Link from "next/link";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { env } from "@/lib/env";
import { isCorrectionIntakeEnabled } from "@/lib/intake";

export const metadata: Metadata = {
  title: "About",
  description:
    "PhilFacilities is an independent, source-linked registry of Philippine public facilities. How records are published, and how to reuse or correct them.",
};

const principles: [string, string][] = [
  [
    "Source values stay as published",
    "Original files and values are never overwritten. A published record links back to its release and source row.",
  ],
  [
    "Every value carries its source",
    "Agency, dataset, release, retrieval time, reference period and source record ID travel with the value.",
  ],
  [
    "Unknown is not false",
    "Missing status, coordinates, capacity or services stay unknown. They are never shown as zero, false or closed.",
  ],
  [
    "No silent merges",
    "Records merge only on a stable agency ID or a strong shared link. Uncertain pairs stay separate for review.",
  ],
  [
    "Dates stay separate",
    "Source publication, reference period, retrieval, processing and record update times are five different dates.",
  ],
  [
    "Code rights are not data rights",
    "The code is Apache-2.0. Each dataset has its own reuse decision, recorded before anything is published.",
  ],
];

export default function AboutPage() {
  const intakeEnabled = isCorrectionIntakeEnabled();

  return (
    <div className="container-page py-10">
      <Breadcrumbs items={[{ label: "About" }]} />
      <p className="eyebrow mb-[5px]">About</p>
      <h1 className="mb-[20px] max-w-4xl">About PhilFacilities</h1>
      <p className="mb-[20px] max-w-3xl font-sans text-[24px] leading-[30px]">
        PhilFacilities is an independent registry of Philippine schools, health facilities and other
        public facilities. Each record links back to the agency release it came from.
      </p>
      <p className="mb-0 max-w-3xl font-sans text-[19px] leading-[25px]">
        The directory, map, downloads and API all read the same published records. Coverage is
        partial: it includes only releases we could verify and clear for publication. The{" "}
        <Link href="/methodology">methodology</Link> page explains the checks.
        {env.statusUrl ? (
          <>
            {" "}
            The <a href={env.statusUrl}>status page</a> shows live uptime for this deployment.
          </>
        ) : null}
      </p>

      <section className="mt-[40px] max-w-3xl">
        <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">What it contains</h2>
        <ul className="m-0 ml-5 list-disc space-y-[10px] font-sans text-[19px] leading-[25px]">
          <li>
            <strong>Schools</strong> — OSM-mapped schools and DepEd EBEIS institution-level records.
            School-head names and other personal fields are not published.
          </li>
          <li>
            <strong>Health facilities</strong> — PhilHealth accredited providers with dated evidence,
            plus OSM-mapped health features, each with a stated location precision.
          </li>
          <li>
            <strong>Other public facilities</strong> — government offices, libraries, transport,
            markets and similar records from the sources listed in the register.
          </li>
          <li>
            <strong>Geography</strong> — a versioned PSGC snapshot (BetterGov Q2 2024 mirror) used for
            place codes. It is labelled as a mirror, not the latest PSA release.
          </li>
          <li>
            <strong>Provenance and quality</strong> — source record IDs, release labels, reference
            periods, retrieval times, match evidence, rights status and missing-field warnings on
            every record.
          </li>
        </ul>
      </section>

      <section className="mt-[40px] max-w-3xl">
        <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">How a record gets published</h2>
        <p className="mb-[10px] font-sans text-[19px] leading-[25px]">
          A source file is stored exactly as received and given a SHA-256 checksum. A named parser
          reads it, checks are run on the rows, and matches are resolved against existing records.
          Nothing is published until the dataset has a public rights state and an approved
          publication gate.
        </p>
        <p className="mb-0 font-sans text-[19px] leading-[25px]">
          Synthetic test records exist in development only. They are labelled{" "}
          <code>is_synthetic=true</code> and are never presented as official records.
        </p>
      </section>

      <section className="mt-[40px] max-w-3xl">
        <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Principles</h2>
        <ol className="m-0 ml-5 list-decimal space-y-[10px] font-sans text-[19px] leading-[25px]">
          {principles.map(([title, body]) => (
            <li key={title}>
              <strong>{title}.</strong> {body}
            </li>
          ))}
        </ol>
      </section>

      <section className="mt-[40px] max-w-3xl">
        <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">What we do not claim</h2>
        <ul className="m-0 ml-5 list-disc space-y-[10px] font-sans text-[19px] leading-[25px]">
          <li>That the registry lists every facility in the country.</li>
          <li>That a listed facility is open today.</li>
          <li>That a centroid or geocoded point is a building’s surveyed position.</li>
          <li>That two agencies using the same name describe the same site.</li>
          <li>That a source being public within its own system allows republication here.</li>
        </ul>
      </section>

      <section id="corrections" className="mt-[40px] max-w-3xl">
        <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Report a correction</h2>
        <p className="mb-[10px] font-sans text-[19px] leading-[25px]">
          Name the facility, the field at issue, and the source release you are relying on. Link a
          public official document if you have one. Do not send personal information about facility
          staff or learners.
        </p>
        {intakeEnabled ? (
          <p className="mb-0 font-sans text-[19px] leading-[25px]">
            On a facility profile, <strong>Suggest a correction</strong> opens the intake form. It asks
            only for the field, the proposed value, a reason, and an optional public URL — no name,
            email or contact detail. A submission goes to human review and never edits public data
            directly.
          </p>
        ) : (
          <p className="mb-0 font-sans text-[19px] leading-[25px]">
            Correction intake is not enabled in this deployment, so there is no public form to send
            one to. Do not treat this site as a channel for official corrections.
          </p>
        )}
      </section>

      <section id="licensing" className="mt-[40px] max-w-3xl border-t border-[#cecece] pt-[30px]">
        <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Licensing and reuse</h2>
        <div className="space-y-[10px] font-sans text-[19px] leading-[25px]">
          <p className="m-0">
            <strong>Code:</strong> Apache-2.0. Reuse, modify and distribute the implementation under
            that licence.
          </p>
          <p className="m-0">
            <strong>Data:</strong> rights vary by source and release. A public API or download is not a
            blanket open-data licence. Check each dataset&apos;s redistribution status and terms
            before reuse.
          </p>
          <p className="m-0">
            <strong>Contributions:</strong> source adapters must preserve raw payloads, record parser
            and schema versions, validate before publishing, and include fixture-based tests.
          </p>
        </div>
      </section>
    </div>
  );
}

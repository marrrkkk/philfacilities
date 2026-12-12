import { DataTable, DocSection, Note } from "@/components/methodology/methodology-doc";
import {
  deliveryCards,
  geographyCards,
  precisionLevels,
  publicationChecklist,
  publicationDocumentation,
  rightsStates,
} from "@/lib/methodology";

function CopyCards({ cards }: { cards: { title: string; body: string }[] }) {
  return (
    <div className="grid gap-x-[30px] gap-y-[20px] sm:grid-cols-2">
      {cards.map((card) => (
        <div key={card.title}>
          <h3 className="mb-[10px] font-sans text-[19px] font-bold leading-[25px]">{card.title}</h3>
          <p className="mb-0 font-sans text-[19px] leading-[25px]">{card.body}</p>
        </div>
      ))}
    </div>
  );
}

export function RightsSection() {
  return (
    <DocSection
      id="rights"
      number={7}
      title="Rights and privacy"
      lede="Getting a file and publishing it are separate decisions. A record goes public only when the rights state, the publication gate and a field-by-field privacy check all pass."
    >
      <div>
        <h3 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">The eligibility checklist</h3>
        <ol className="m-0 ml-5 list-decimal space-y-[10px] font-sans text-[19px] leading-[25px]">
          {publicationChecklist.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ol>
      </div>
      <DataTable
        label="Publication rights states"
        columns={["Rights state", "Meaning and public effect"]}
        rows={rightsStates}
      />
      <Note tone="warning" title="When a source says no, we stop">
        A missing licence proves nothing either way. The decision rests on what the source actually
        says. Login walls, agreements, FOI conditions, personal data and security concerns keep
        records out of the public API. The Apache-2.0 licence covers the code, not the data.
      </Note>
      <p className="mb-0 font-sans text-[19px] leading-[25px]">{publicationDocumentation}</p>
    </DocSection>
  );
}

export function GeographySection() {
  return (
    <DocSection
      id="geography"
      number={8}
      title="Location"
      lede="Geography has its own releases, separate from facility files. PSGC codes stay strings. Map boundaries are reference geometry. Each point records how it was found."
    >
      <CopyCards cards={geographyCards} />
      <DataTable label="Location precision vocabulary" columns={["Precision", "What it means"]} rows={precisionLevels} />
      <p className="mb-0 font-sans text-[19px] leading-[25px]">
        Five dates mean five different things: when the agency published the file, the period it
        describes, when we fetched it, when we finished processing it, and when the canonical record
        last changed. They are not interchangeable. A map marker shows the precision it was given,
        nothing more.
      </p>
    </DocSection>
  );
}

export function DeliverySection() {
  return (
    <DocSection
      id="delivery"
      number={9}
      title="Delivery"
      lede="The API, the directory, the map, the downloads and the MCP adapter read the same published records. One publication gate covers all of them."
    >
      <CopyCards cards={deliveryCards} />
      <p className="mb-0 font-sans text-[19px] leading-[25px]">
        <strong>Corrections.</strong> Facility pages can carry an opt-in report form. A submission
        creates an internal <code>pending</code> suggestion with the reporter&apos;s evidence link. It
        does not edit the published record. A maintainer applies a correction only with official
        evidence, as a source-linked assertion under the same gate. Reviewer names and notes are
        never shown.
      </p>
      <Note title="Public reads need no key">
        Read endpoints are open but rate-limited. The code is Apache-2.0. Each dataset still carries
        its own reuse decision.
      </Note>
    </DocSection>
  );
}

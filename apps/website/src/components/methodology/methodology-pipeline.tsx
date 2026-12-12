import { DocSection, Note } from "@/components/methodology/methodology-doc";
import {
  connectorCards,
  evidenceLabels,
  layerFlow,
  pipelineStages,
  skipReasonGroups,
  sourceStages,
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

export function PipelineSection() {
  return (
    <DocSection
      id="pipeline"
      number={1}
      title="The steps, in order"
      lede="A file goes through nine stages before it reaches the directory. Each stage has one check. No stage on its own grants permission to publish."
    >
      <div>
        <h3 className="mb-[10px] font-sans text-[19px] font-bold leading-[25px]">Where the data goes</h3>
        <p className="mb-[10px] font-sans text-[19px] leading-[25px]">
          {layerFlow.map((layer, index) => (
            <span key={layer}>
              {index > 0 ? <span aria-hidden="true"> → </span> : null}
              {layer}
            </span>
          ))}
        </p>
        <p className="mb-0 font-sans text-base leading-[20px] text-[#484949]">
          The site, the map, the downloads and the MCP server all read from that API. None of them
          writes to the database behind it.
        </p>
      </div>

      <ol className="m-0 space-y-[30px] p-0">
        {pipelineStages.map((stage) => (
          <li key={stage.number} className="list-none">
            <h3 className="mb-[10px] font-sans text-[24px] font-bold leading-[30px]">
              {stage.number}. {stage.title}
            </h3>
            <p className="mb-[10px] font-sans text-[19px] font-bold leading-[25px]">{stage.summary}</p>
            <p className="mb-[15px] font-sans text-[19px] leading-[25px]">{stage.detail}</p>
            <p className="mb-0 border-l-[10px] border-[#cecece] pl-[15px] font-sans text-[19px] leading-[25px]">
              <strong>Guardrail:</strong> {stage.guardrail}
            </p>
          </li>
        ))}
      </ol>
    </DocSection>
  );
}

export function DiscoverySection() {
  return (
    <DocSection
      id="discovery"
      number={2}
      title="Finding sources"
      lede="The register records what was checked: the file or page, the access barrier, and the rights finding. Keeping those facts separate shows why a dataset was used, trimmed or left alone."
    >
      <div className="grid gap-x-[30px] gap-y-[30px] lg:grid-cols-2">
        <div>
          <h3 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Evidence grades</h3>
          <dl className="m-0">
            {evidenceLabels.map((item) => (
              <div
                key={item.term}
                className="flex flex-wrap gap-x-[20px] gap-y-[5px] border-b border-[#cecece] py-[10px]"
              >
                <dt className="w-full font-sans text-[19px] font-bold leading-[25px] sm:w-1/3">{item.term}</dt>
                <dd className="m-0 min-w-0 flex-1 font-sans text-[19px] leading-[25px]">{item.value}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div>
          <h3 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">One step at a time</h3>
          <p className="mb-[10px] font-sans text-[19px] leading-[25px]">
            A source moves through nine states: {sourceStages.join(" → ")}. It does not skip steps.
          </p>
          <p className="mb-[10px] font-sans text-[19px] leading-[25px]">
            Blockers are tracked separately: ACCESS_BLOCKED, HUMAN_DOWNLOAD_REQUIRED, FOI_REQUIRED,
            AGREEMENT_REQUIRED, RIGHTS_UNKNOWN, PARTIAL_COVERAGE and STALE_SOURCE. A homepage that
            loads says nothing about whether its data endpoint works.
          </p>
          <h4 className="mb-[10px] font-sans text-[19px] font-bold leading-[25px]">Source roles</h4>
          <p className="mb-0 font-sans text-[19px] leading-[25px]">
            Facility of record, official directory, project or inventory, GIS layer, enrichment
            source, or a custodian not yet checked. If an agency lists a private clinic, it stays
            private. The publisher is not the owner unless the source says so.
          </p>
        </div>
      </div>
      <Note title="Blocked sources stay on the list">
        If a source is skipped, it stays in the register with the reason and the official route
        someone else can use. It is checked again on a schedule. A login wall or a CAPTCHA is not
        treated as an open download.
      </Note>
    </DocSection>
  );
}

export function AcquisitionSection() {
  return (
    <DocSection
      id="acquisition"
      number={3}
      title="Getting the file"
      lede="We fetch one specific artifact: the dated file, result set or map layer that was inspected. Connectors fetch. They do not decide what the rows mean."
    >
      <CopyCards cards={connectorCards} />
      <div className="grid gap-x-[30px] gap-y-[20px] lg:grid-cols-3">
        {skipReasonGroups.map((group) => (
          <div key={group.title}>
            <h3 className="mb-[10px] font-sans text-[19px] font-bold leading-[25px]">{group.title}</h3>
            <p className="mb-0 font-mono text-sm leading-[20px] text-[#484949]">{group.codes}</p>
          </div>
        ))}
      </div>
      <p className="mb-0 font-sans text-[19px] leading-[25px]">
        Each attempt adds a source check with the final URL, HTTP status, ETag, Last-Modified,
        content length, checksum, duration and the next check date. A successful check shows the
        source is reachable. It publishes nothing.
      </p>
    </DocSection>
  );
}

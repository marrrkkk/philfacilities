import { ArrowRight, BarChart3, Database, Download, FileCheck2, GitBranch, Layers, LockKeyhole, Search, ShieldCheck } from "lucide-react";

import { DocSection, Note } from "@/components/methodology/methodology-doc";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  connectorCards,
  evidenceLabels,
  layerFlow,
  pipelineStages,
  skipReasonGroups,
  sourceStages,
} from "@/lib/methodology";

const stageIcons = [Search, Download, Database, FileCheck2, ShieldCheck, Layers, GitBranch, LockKeyhole, BarChart3];

function CopyCards({ cards }: { cards: { title: string; body: string }[] }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {cards.map((card) => (
        <Card key={card.title}>
          <CardContent>
            <p className="font-ui text-sm font-bold">{card.title}</p>
            <p className="mt-2 font-sans text-sm leading-relaxed text-muted-foreground">{card.body}</p>
          </CardContent>
        </Card>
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
      lede="A file goes through nine stages before it reaches the directory. Each one has a specific check, and none of them decides on its own that a record may be published."
    >
      <div className="border border-border bg-secondary p-4">
        <p className="eyebrow text-muted-foreground">Where the data goes</p>
        <ol className="mt-3 flex flex-wrap items-center gap-2">
          {layerFlow.map((layer, index) => (
            <li key={layer} className="flex items-center gap-2">
              <span className="border border-primary bg-white px-2 py-1 font-ui text-[11px] font-bold uppercase tracking-wide text-primary">
                {layer}
              </span>
              {index < layerFlow.length - 1 ? <ArrowRight aria-hidden="true" className="size-3 text-muted-foreground" /> : null}
            </li>
          ))}
        </ol>
        <p className="mt-3 font-sans text-xs leading-relaxed text-muted-foreground">
          The site, the map, the downloads and the MCP server all read from that API. None of
          them writes to the database behind it.
        </p>
      </div>

      <ol className="space-y-4">
        {pipelineStages.map((stage, index) => {
          const Icon = stageIcons[index];
          return (
            <li key={stage.number}>
              <Card>
                <CardHeader className="flex flex-row items-start gap-4">
                  <span aria-hidden="true" className="flex size-9 shrink-0 items-center justify-center border border-primary font-ui text-xs font-bold text-primary">
                    {stage.number}
                  </span>
                  <div className="min-w-0 flex-1">
                    <CardTitle className="text-xl">{stage.title}</CardTitle>
                    <p className="mt-1 font-sans text-sm text-muted-foreground">{stage.summary}</p>
                  </div>
                  <Icon aria-hidden="true" className="size-5 shrink-0 text-primary" />
                </CardHeader>
                <CardContent>
                  <p className="font-sans text-sm leading-relaxed text-slate-alt">{stage.detail}</p>
                  <p className="mt-3 border-l-2 border-accent pl-3 font-ui text-xs font-bold leading-relaxed text-foreground">
                    Guardrail: {stage.guardrail}
                  </p>
                </CardContent>
              </Card>
            </li>
          );
        })}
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
      lede="We write down what we actually saw: the file, the page, the access barrier, the rights finding. Keeping those separate makes it clear later why we used a dataset, trimmed it or left it alone."
    >
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Evidence grades</CardTitle></CardHeader>
          <CardContent className="space-y-2 font-sans text-xs leading-relaxed text-muted-foreground">
            {evidenceLabels.map((item) => (
              <p key={item.term}>
                <strong className="font-ui text-foreground">{item.term}:</strong> {item.value}
              </p>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>One step at a time</CardTitle></CardHeader>
          <CardContent>
            <ol className="flex flex-wrap gap-1.5">
              {sourceStages.map((stage, index) => (
                <li key={stage} className="border border-border bg-secondary px-2 py-1 font-mono text-[10px] font-bold text-primary">
                  {String(index + 1).padStart(2, "0")} {stage}
                </li>
              ))}
            </ol>
            <p className="mt-4 font-sans text-sm leading-relaxed text-muted-foreground">
              Blockers are tracked separately: ACCESS_BLOCKED, HUMAN_DOWNLOAD_REQUIRED,
              FOI_REQUIRED, AGREEMENT_REQUIRED, RIGHTS_UNKNOWN, PARTIAL_COVERAGE and
              STALE_SOURCE. A homepage that loads says nothing about whether its data
              endpoint works.
            </p>
            <div className="mt-4 border-t border-border pt-3">
              <p className="font-ui text-xs font-bold uppercase tracking-wide">Source roles</p>
              <p className="mt-2 font-sans text-sm leading-relaxed text-muted-foreground">
                Facility of record, official directory, project or inventory, GIS layer,
                enrichment source, or a custodian we have not checked yet. If an agency lists
                a private clinic, it stays private. The publisher is not the owner unless the
                source says so.
              </p>
            </div>
          </CardContent>
        </Card>
      </div>
      <Note title="Blocked sources stay on the list">
        If a source is skipped, we keep it in the register with the reason and the official
        route someone else can use. We check it again on a schedule. We do not pretend a
        login wall or a CAPTCHA is an open download.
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
      lede="We fetch one specific artifact: the dated file, result set or map layer we inspected. Connectors do the fetching. They do not decide what the rows mean."
    >
      <CopyCards cards={connectorCards} />
      <div className="grid gap-4 lg:grid-cols-3">
        {skipReasonGroups.map((group) => (
          <Card key={group.title}>
            <CardHeader><CardTitle className="text-base">{group.title}</CardTitle></CardHeader>
            <CardContent>
              <p className="font-mono text-[11px] leading-relaxed text-muted-foreground">{group.codes}</p>
            </CardContent>
          </Card>
        ))}
      </div>
      <p className="font-sans text-sm leading-relaxed text-muted-foreground">
        Each attempt adds a source check with the final URL, HTTP status, ETag,
        Last-Modified, content length, checksum, how long it took and when to check again. A
        check that succeeds only tells us the source is reachable. It publishes nothing.
      </p>
    </DocSection>
  );
}

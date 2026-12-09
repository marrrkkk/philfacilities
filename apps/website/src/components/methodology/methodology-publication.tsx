import { DataTable, DocSection, Note } from "@/components/methodology/methodology-doc";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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

export function RightsSection() {
  return (
    <DocSection
      id="rights"
      number={7}
      title="Rights and privacy"
      lede="Getting a file and publishing it are two different decisions. A record goes public only after the rights state, the publication gates and a field-by-field privacy check all say yes."
    >
      <Card>
        <CardHeader><CardTitle>The eligibility checklist</CardTitle></CardHeader>
        <CardContent>
          <ol className="grid gap-3 md:grid-cols-2">
            {publicationChecklist.map((item, index) => (
              <li key={item} className="flex gap-3 border-l-2 border-accent pl-3">
                <span aria-hidden="true" className="font-ui text-xs font-bold text-primary">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <span className="font-sans text-sm leading-relaxed text-muted-foreground">{item}</span>
              </li>
            ))}
          </ol>
        </CardContent>
      </Card>
      <DataTable
        label="Publication rights states"
        columns={["Rights state", "Meaning and public effect"]}
        rows={rightsStates}
      />
      <Note tone="warning" title="When a source says no, we stop">
        A missing licence tells us nothing either way. We look at what the source actually
        says. Login walls, agreements, FOI conditions, personal data and security concerns
        keep records out of the public API. Our Apache-2.0 licence covers the code, not the
        data behind it.
      </Note>
      <p className="font-sans text-sm leading-relaxed text-muted-foreground">{publicationDocumentation}</p>
    </DocSection>
  );
}

export function GeographySection() {
  return (
    <DocSection
      id="geography"
      number={8}
      title="Location"
      lede="Geography has its own releases, separate from facility files. PSGC codes stay strings, map boundaries are reference geometry, and each point records how it was found."
    >
      <CopyCards cards={geographyCards} />
      <DataTable label="Location precision vocabulary" columns={["Precision", "What it means"]} rows={precisionLevels} />
      <p className="font-sans text-sm leading-relaxed text-muted-foreground">
        Five dates mean five different things: when the agency published the file, the period
        it describes, when we fetched it, when we finished processing it, and when the
        canonical record last changed. They are not interchangeable. A map marker also shows
        the precision it was given, nothing more.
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
      lede="The API, the directory, the map, the downloads and the MCP adapter read the same published records. They share one publication gate and none of them has a side door."
    >
      <CopyCards cards={deliveryCards} />
      <Note title="Public reads need no key">
        Read endpoints are open but rate-limited. The code is Apache-2.0; each dataset still
        carries its own reuse decision.
      </Note>
    </DocSection>
  );
}

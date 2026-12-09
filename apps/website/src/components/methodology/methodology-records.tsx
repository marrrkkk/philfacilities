import { DataTable, DocSection, Note } from "@/components/methodology/methodology-doc";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { identityEvidence, preservationCards, validationChecks } from "@/lib/methodology";

export function PreservationSection() {
  return (
    <DocSection
      id="preservation"
      number={4}
      title="Keeping the original file"
      lede="Before we read a single field, we store the bytes exactly as they arrived. That file is what a published value points back to, and what a replay starts from."
    >
      <div
        role="region"
        aria-label="Raw storage path pattern"
        tabIndex={0}
        className="overflow-x-auto border border-border bg-foreground p-4 font-mono text-xs leading-relaxed text-white/90"
      >
        <code>var/raw/&lt;agency&gt;/&lt;dataset&gt;/&lt;release&gt;/&lt;sha256-prefix&gt;-&lt;filename&gt;</code>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        {preservationCards.map((card) => (
          <Card key={card.title}>
            <CardContent>
              <p className="font-ui text-sm font-bold">{card.title}</p>
              <p className="mt-2 font-sans text-sm leading-relaxed text-muted-foreground">{card.body}</p>
            </CardContent>
          </Card>
        ))}
      </div>
      <Note title="We publish fields, not the source file">
        Raw objects stay private. We publish the derived fields and their metadata. Putting a
        publisher&apos;s file back online needs that publisher&apos;s permission.
      </Note>
    </DocSection>
  );
}

export function ParsingSection() {
  return (
    <DocSection
      id="parsing"
      number={5}
      title="Reading and checking"
      lede="An adapter reads the stored file, does parse → validate → normalize, and checks the headings itself. Each value keeps its row or page number. If the shape or quality is wrong, there is no release."
    >
      <DataTable
        label="Validation checks applied before canonical writes"
        columns={["Check", "What it enforces"]}
        rows={validationChecks}
      />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Enrichment-only releases</CardTitle></CardHeader>
          <CardContent>
            <p className="font-sans text-sm leading-relaxed text-muted-foreground">
              Rows add evidence to an existing facility by stable agency ID. They fill only
              null or placeholder fields, never rename or reclassify an established record,
              and may create a typed profile when one is missing. Official masterlists and
              national health registries use this mode.
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Link-only releases</CardTitle></CardHeader>
          <CardContent>
            <p className="font-sans text-sm leading-relaxed text-muted-foreground">
              Historical or community-compiled snapshots link by exact entity ID and are
              stored as evidence only. They never create a facility; an unmatched ID becomes
              a quality issue rather than a new record.
            </p>
          </CardContent>
        </Card>
      </div>
      <Note title="Odd coordinates stay, with a warning">
        We do not quietly delete or adjust a point that looks wrong. A row with an address but
        no coordinate is kept with no geometry. It still appears in the directory; the map
        just has nothing to draw for it.
      </Note>
    </DocSection>
  );
}

export function IdentitySection() {
  return (
    <DocSection
      id="identity"
      number={6}
      title="Matching records"
      lede="Two agencies can describe the same school or clinic. We keep both rows as evidence and match on identifiers and place before we look at how alike the names are."
    >
      <DataTable label="Identity evidence order" columns={["Evidence", "Rule"]} rows={identityEvidence} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>When a merge is allowed</CardTitle></CardHeader>
          <CardContent className="space-y-2 font-sans text-sm leading-relaxed text-muted-foreground">
            <p>
              We fold names only to compare them: case, punctuation, connector words, legal
              forms and school-type abbreviations. The original value on the source row is
              untouched.
            </p>
            <p>
              A group merges when every pair qualifies and one strong link joins them: a
              shared official ID, the same barangay, an address in common, or points within
              250 m. The same name in the same city usually is not enough.
            </p>
            <p>
              A school matched to a clinic waits for a person. When we merge, the old record
              stays inside the system as a tombstone, its old URL still works, and the merge
              can be undone.
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Field-level fusion</CardTitle></CardHeader>
          <CardContent className="space-y-2 font-sans text-sm leading-relaxed text-muted-foreground">
            <p>
              Only the latest published, cleared release from each dataset takes part. A
              blank claim is skipped; it does not become zero or false.
            </p>
            <p>
              An authority beats a crowd, two agencies agreeing beat one, and newer beats
              older. That order matters more than how often a value appears. Two agencies
              agreeing give <code>agreed</code>; one publisher gives <code>single_source</code>.
            </p>
            <p>
              When sources disagree we mark <code>conflict</code> and keep the other values.
              Only a short allowlist is applied: subtype, ownership, access, record status.
              Names stay as the source wrote them.
            </p>
          </CardContent>
        </Card>
      </div>
      <p className="font-sans text-sm leading-relaxed text-muted-foreground">
        <strong className="font-ui text-foreground">Pending pairs wait for better evidence.</strong>{" "}
        They are generated the same way every time, from the method, algorithm version and
        source rows. A later pass checks them again against what we now know, merges the ones
        that still hold up and closes the rest with a reason.
      </p>
    </DocSection>
  );
}

import { DataTable, DocSection, Note } from "@/components/methodology/methodology-doc";
import { identityEvidence, preservationCards, validationChecks } from "@/lib/methodology";

export function PreservationSection() {
  return (
    <DocSection
      id="preservation"
      number={4}
      title="Keeping the original file"
      lede="Before a single field is read, the bytes are stored exactly as they arrived. Published values point back to that file, and replays start from it."
    >
      <div
        role="region"
        aria-label="Raw storage path pattern"
        tabIndex={0}
        className="overflow-x-auto border-l-[10px] border-[#cecece] bg-[#f3f3f3] p-[15px] font-mono text-base leading-[25px] text-[#0b0c0c]"
      >
        <code>var/raw/&lt;agency&gt;/&lt;dataset&gt;/&lt;release&gt;/&lt;sha256-prefix&gt;-&lt;filename&gt;</code>
      </div>
      <div className="grid gap-x-[30px] gap-y-[20px] sm:grid-cols-2">
        {preservationCards.map((card) => (
          <div key={card.title}>
            <h3 className="mb-[10px] font-sans text-[19px] font-bold leading-[25px]">{card.title}</h3>
            <p className="mb-0 font-sans text-[19px] leading-[25px]">{card.body}</p>
          </div>
        ))}
      </div>
      <Note title="We publish fields, not the source file">
        Raw objects stay private. Derived fields and their metadata are published. Putting a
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
      lede="An adapter reads the stored file in three steps: parse, validate, normalize. It checks the column headings itself. Each value keeps its row or page number. If the shape or quality is wrong, there is no release."
    >
      <DataTable
        label="Validation checks applied before canonical writes"
        columns={["Check", "What it enforces"]}
        rows={validationChecks}
      />
      <div className="grid gap-x-[30px] gap-y-[20px] lg:grid-cols-2">
        <div>
          <h3 className="mb-[10px] font-sans text-[24px] font-bold leading-[30px]">Enrichment-only releases</h3>
          <p className="mb-0 font-sans text-[19px] leading-[25px]">
            Rows add evidence to an existing facility by stable agency ID. They fill only null or
            placeholder fields. They never rename or reclassify an established record, and may
            create a typed profile when one is missing. Official masterlists and national health
            registries use this mode.
          </p>
        </div>
        <div>
          <h3 className="mb-[10px] font-sans text-[24px] font-bold leading-[30px]">Link-only releases</h3>
          <p className="mb-0 font-sans text-[19px] leading-[25px]">
            Historical or community-compiled snapshots link by exact entity ID and are stored as
            evidence only. They never create a facility. An unmatched ID becomes a quality issue
            rather than a new record.
          </p>
        </div>
      </div>
      <Note title="Odd coordinates stay, with a warning">
        A point that looks wrong is not deleted or quietly adjusted. A row with an address but no
        coordinate is kept with no geometry. It still appears in the directory; the map has nothing
        to draw for it.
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
      lede="Two agencies can describe the same school or clinic. Both rows stay on file as evidence. Matching uses identifiers and place first; name similarity on its own is not identity."
    >
      <DataTable label="Identity evidence order" columns={["Evidence", "Rule"]} rows={identityEvidence} />
      <div className="grid gap-x-[30px] gap-y-[20px] lg:grid-cols-2">
        <div>
          <h3 className="mb-[10px] font-sans text-[24px] font-bold leading-[30px]">When a merge is allowed</h3>
          <div className="space-y-[10px] font-sans text-[19px] leading-[25px]">
            <p className="m-0">
              Names are folded only for comparison: case, punctuation, connector words, legal forms
              and school-type abbreviations. The original value on the source row is untouched.
            </p>
            <p className="m-0">
              A group merges when every pair qualifies and one strong link joins them: a shared
              official ID, the same barangay, an address in common, or points within 250 m. The same
              name in the same city is usually not enough.
            </p>
            <p className="m-0">
              A school matched to a clinic waits for a person. A merged record stays in the system
              as a tombstone, its old URL still works, and the merge can be undone.
            </p>
          </div>
        </div>
        <div>
          <h3 className="mb-[10px] font-sans text-[24px] font-bold leading-[30px]">Field-level fusion</h3>
          <div className="space-y-[10px] font-sans text-[19px] leading-[25px]">
            <p className="m-0">
              Only the latest published, cleared release from each dataset takes part. A blank claim
              is skipped. It does not become zero or false.
            </p>
            <p className="m-0">
              An authority beats a crowd, two agencies agreeing beat one, and newer beats older.
              Frequency does not decide. Two agencies agreeing give <code>agreed</code>; one publisher
              gives <code>single_source</code>.
            </p>
            <p className="m-0">
              When sources disagree the result is marked <code>conflict</code> and the other values
              are kept. Only a short allowlist is applied: subtype, ownership, access, record status.
              Names stay as the source wrote them.
            </p>
          </div>
        </div>
      </div>
      <p className="mb-0 font-sans text-[19px] leading-[25px]">
        <strong>Pending pairs wait for better evidence.</strong> They are generated the same way
        every time, from the method, algorithm version and source rows. A later pass checks them
        again against current evidence, merges the ones that still hold up, and closes the rest with
        a reason.
      </p>
    </DocSection>
  );
}

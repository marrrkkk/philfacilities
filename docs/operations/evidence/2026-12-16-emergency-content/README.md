# Emergency content evidence — 2026-12-16

Scope: `/emergency` and the three topic pages (`animal-bite-rabies`,
`snakebite`, `chest-pain-stroke`) shipped with the Pasilidad-inspired
consumer layer (`docs/superpowers/plans/2026-12-16-pasilidad-integration.md`,
Task 8).

## Sources checked (2026-12-16)

| Topic | Source | Verification |
|---|---|---|
| Animal bite / rabies | WHO rabies fact sheet — https://www.who.int/news-room/fact-sheets/detail/rabies | Fetched live; page title “Rabies” confirmed. Steps paraphrased (wound washing, same-day PEP assessment, no home remedies). |
| Snakebite | WHO snakebite envenoming fact sheet — https://www.who.int/news-room/fact-sheets/detail/snakebite-envenoming | Fetched live; page title “Snakebite envenoming” confirmed. Steps paraphrased (immobilize, no cutting/tourniquet, transport to hospital). |
| Chest pain & stroke | WHO stroke fact sheet — https://www.who.int/news-room/fact-sheets/detail/stroke | Fetched live; page title “Stroke” confirmed. FAST signs, call emergency, rest, do not self-drive, hands-only CPR if trained. |
| Chest pain (citations) | WHO cardiovascular diseases fact sheet — https://www.who.int/news-room/fact-sheets/detail/cardiovascular-diseases-(cvds) | Fetched live in review fix pass; page title “Cardiovascular diseases (CVDs)” confirmed. Cited on the rest/dispatcher steps. |

Pasilidad PH copy was **not** copied (licence unknown); wording is original
paraphrase of the WHO guidance above.

## Hotline numbers

| Number | Status |
|---|---|
| 911 (emergency) | Philippine unified emergency number shown on the pages; citation points to doh.gov.ph. |
| Philippine Red Cross 143 | **Verified on the primary source**: redcross.org.ph footer states “Emergency Hotline: 143” (checked 2026-12-16). |
| Poison Control (02) 8524-1078 | **Removed 2026-12-16 (review fix)** — could not be re-verified against the agency’s own page (web search unavailable, direct fetch unsuccessful). Re-add only with a primary-source citation. |
| RITM (02) 8807-2631 | **Removed 2026-12-16 (review fix)** — ritm.gov.ph returns 403 to automated fetches, so the number could not be re-verified. Re-add only with a primary-source citation. |

## Review status — OPEN

No named medical specialist has reviewed this content yet. The plan’s
review gate (named sign-off before the nav link) was explicitly overridden
by the project owner (“implement all of that”, 2026-12-16). In mitigation,
every page states “Specialist review pending — first-aid information, not
medical advice”, steps are conservative (call emergency services, do not
self-treat, follow dispatcher instructions), and no medication advice is
given. The two hotline numbers that could not be re-verified against their
agencies were removed in the review fix pass (see table above) rather than
shown. **Action before any wider promotion:** a qualified reviewer should
check the three topics, then record their name/date here and remove the
pending-review lines from the pages.

## Capability honesty

- Animal-bite CTA filters by the ADR 0017 `animal_bite_center` capability
  (exact published facility types). Snakebite and chest-pain CTAs go to
  hospitals by subtype and say plainly that antivenom stock is **not
  recorded** in PhilFacilities.

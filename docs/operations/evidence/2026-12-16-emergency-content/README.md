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

Pasilidad PH copy was **not** copied (licence unknown); wording is original
paraphrase of the WHO guidance above.

## Hotline numbers

| Number | Status |
|---|---|
| 911 (emergency) | Philippine unified emergency number, as displayed on Pasilidad PH (browsed 2026-12-16). |
| Philippine Red Cross 143 | **Verified on the primary source**: redcross.org.ph footer states “Emergency Hotline: 143” (checked 2026-12-16). |
| Poison Control (02) 8524-1078 | As displayed on Pasilidad PH (2026-12-16). **Not independently re-verified** — re-check against UP Manila/PGH before promoting these pages further. |
| RITM (02) 8807-2631 | As displayed on Pasilidad PH (2026-12-16). The RITM site returned 403 to automated fetches. **Not independently re-verified** — re-check before promotion. |

## Review status — OPEN

No named medical specialist has reviewed this content yet. The plan’s
review gate (named sign-off before the nav link) was explicitly overridden
by the project owner (“implement all of that”, 2026-12-16). In mitigation,
every page states “Specialist review pending — first-aid information, not
medical advice”, steps are conservative (call emergency services, do not
self-treat, follow dispatcher instructions), and no medication advice is
given. **Action before any wider promotion:** a qualified reviewer should
check the three topics and the two unverified hotline numbers, then record
their name/date here and remove the pending-review lines from the pages.

## Capability honesty

- Animal-bite CTA filters by the ADR 0017 `animal_bite_center` capability
  (exact published facility types). Snakebite and chest-pain CTAs go to
  hospitals by subtype and say plainly that antivenom stock is **not
  recorded** in PhilFacilities.

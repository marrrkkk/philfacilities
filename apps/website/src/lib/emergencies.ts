/**
 * Emergency topic content. Steps are paraphrased from official guidance
 * (WHO fact sheets; Philippine hotlines as published by the agencies
 * themselves — see docs/operations/evidence/2026-12-16-emergency-content/
 * for the verification notes). Each step carries its source URL.
 *
 * Directory CTAs link only to filters PhilFacilities can evidence.
 * Where no such filter exists (antivenom stock), the topic says so
 * plainly instead of implying a curated list.
 */
export interface EmergencyStep {
  text: string;
  sourceUrl: string;
}

export interface EmergencyTopic {
  slug: string;
  title: string;
  severity: "critical" | "urgent";
  /** One-sentence action summary shown on the index card. */
  summary: string;
  steps: EmergencyStep[];
  capabilityCta: { label: string; href: string };
  /** Honest “not recorded here” note, when PhilFacilities has no such data. */
  notRecordedNote?: string;
  sourceUrl: string;
}

export interface EmergencyHotline {
  label: string;
  number: string;
  href: string;
  sourceUrl: string;
}

const WHO_RABIES = "https://www.who.int/news-room/fact-sheets/detail/rabies";
const WHO_SNAKEBITE = "https://www.who.int/news-room/fact-sheets/detail/snakebite-envenoming";
const WHO_STROKE = "https://www.who.int/news-room/fact-sheets/detail/stroke";
const WHO_CVD = "https://www.who.int/news-room/fact-sheets/detail/cardiovascular-diseases-(cvds)";

// Only numbers verified against the publisher are shown. Poison Control and
// RITM numbers previously transcribed from a third-party directory were
// removed in review (2026-12-16) because they could not be re-verified
// against the agencies' own pages; re-add only with a primary citation.
export const EMERGENCY_HOTLINES: readonly EmergencyHotline[] = [
  { label: "911 Emergency", number: "911", href: "tel:911", sourceUrl: "https://www.doh.gov.ph" },
  { label: "Philippine Red Cross", number: "143", href: "tel:143", sourceUrl: "https://redcross.org.ph" },
];

export const EMERGENCY_TOPICS: readonly EmergencyTopic[] = [
  {
    slug: "animal-bite-rabies",
    title: "Animal Bite (Rabies Prevention)",
    severity: "urgent",
    summary:
      "Wash the wound immediately and thoroughly with soap and running water, then get assessed the same day for rabies post-exposure prophylaxis.",
    steps: [
      {
        text: "Wash the bite wound right away with soap and running water for about 15 minutes. This lowers rabies risk before any treatment.",
        sourceUrl: WHO_RABIES,
      },
      {
        text: "Go to a hospital or animal-bite treatment center the same day to be assessed for rabies vaccine (post-exposure prophylaxis). Do not wait for symptoms.",
        sourceUrl: WHO_RABIES,
      },
      {
        text: "Do not apply chili, herbs, or other home remedies to the wound, and do not squeeze or cut the wound to “let the virus out”.",
        sourceUrl: WHO_RABIES,
      },
      {
        text: "Note what animal it was (owned or stray, vaccinated or not) and, if it is safe, where it went. Health staff may ask whether an owned dog or cat can be observed for 10 days.",
        sourceUrl: WHO_RABIES,
      },
    ],
    capabilityCta: {
      label: "Find animal bite centers",
      href: "/directory?type=health_facility&capability=animal_bite_center",
    },
    sourceUrl: WHO_RABIES,
  },
  {
    slug: "snakebite",
    title: "Snakebite",
    severity: "critical",
    summary:
      "Keep the victim still, immobilize the bitten limb, and transport immediately to a hospital — do not cut, suck, or tie the wound.",
    steps: [
      {
        text: "Move the person away from the snake. Do not try to catch or kill it; a photo taken from a safe distance is enough if safe.",
        sourceUrl: WHO_SNAKEBITE,
      },
      {
        text: "Keep the victim calm and still, and immobilize the bitten limb with a splint or sling. Remove rings or tight items near the bite before swelling starts.",
        sourceUrl: WHO_SNAKEBITE,
      },
      {
        text: "Do not cut the wound, suck out venom, apply a tourniquet, or apply herbs or other traditional treatments.",
        sourceUrl: WHO_SNAKEBITE,
      },
      {
        text: "Transport to a hospital as quickly as possible and call ahead if you can. Antivenom is the specific treatment for envenoming and must be given in a medical facility.",
        sourceUrl: WHO_SNAKEBITE,
      },
    ],
    capabilityCta: {
      label: "Find hospitals",
      href: "/directory?type=health_facility&subtype=HOSPITAL",
    },
    notRecordedNote:
      "Antivenom stock is not recorded in PhilFacilities. This registry does not track which hospitals hold antivenom this week — call the hospital before travelling to confirm vial availability.",
    sourceUrl: WHO_SNAKEBITE,
  },
  {
    slug: "chest-pain-stroke",
    title: "Chest Pain & Stroke Signs",
    severity: "critical",
    summary:
      "Call 911 at once for chest pain or FAST stroke signs (face, arm, speech, time). Do not drive yourself.",
    steps: [
      {
        text: "Call 911 immediately for chest pain/pressure, or for sudden face drooping, arm weakness, speech difficulty, or loss of balance/vision (FAST). Note the time symptoms started.",
        sourceUrl: WHO_STROKE,
      },
      {
        text: "Sit or lie down and rest. Loosen tight clothing. Do not drive yourself to the hospital.",
        sourceUrl: WHO_CVD,
      },
      {
        text: "Unlock the door if you are alone, and stay on the line with the dispatcher. Follow their instructions; do not take medication that was not prescribed for you.",
        sourceUrl: WHO_CVD,
      },
      {
        text: "If the person collapses and is not breathing normally, start hands-only CPR if you are trained and able, and send someone for an AED if one is nearby.",
        sourceUrl: WHO_STROKE,
      },
    ],
    capabilityCta: {
      label: "Find hospitals",
      href: "/directory?type=health_facility&subtype=HOSPITAL",
    },
    sourceUrl: WHO_STROKE,
  },
];

export function getEmergencyTopic(slug: string): EmergencyTopic | undefined {
  return EMERGENCY_TOPICS.find((topic) => topic.slug === slug);
}

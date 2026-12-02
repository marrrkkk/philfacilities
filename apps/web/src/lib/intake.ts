import { apiBaseUrl, type FacilityDetail } from "@/lib/api";

/**
 * Attribute *names* the correction intake accepts on a facility record.
 *
 * These are canonical field names shared with the intake endpoint, not a
 * controlled vocabulary: the API owns the allowed values of each field
 * (`taxonomy.py` and `rights.py`). The web app deliberately does not duplicate
 * those vocabularies here, so this list only says which fields may be
 * reported, never what a valid value is.
 */
export const CORRECTION_ATTRIBUTES = [
  { code: "facility_subtype", label: "Facility subtype" },
  { code: "ownership", label: "Ownership" },
  { code: "ownership_type", label: "Ownership type" },
  { code: "operator_type", label: "Operator type" },
  { code: "record_status", label: "Record status" },
] as const;

export type CorrectionAttribute = (typeof CORRECTION_ATTRIBUTES)[number]["code"];

/** Server-rendered published values, keyed by an allowlisted attribute code. */
export type PublishedCorrectionValues = Partial<Record<CorrectionAttribute, string | null>>;

export const CORRECTION_PROPOSED_MAX = 500;
export const CORRECTION_REASON_MAX = 1000;
// Must match the API's CorrectionIntakeIn.evidence_url max_length.
export const CORRECTION_URL_MAX = 2000;

/** Build-time flag; undefined or anything other than "true" keeps intake off. */
export function isCorrectionIntakeEnabled(): boolean {
  return process.env.NEXT_PUBLIC_CORRECTION_INTAKE_ENABLED === "true";
}

/** Public site key. The server only permits Turnstile when this is configured. */
export function correctionTurnstileSiteKey(): string | undefined {
  const key = process.env.NEXT_PUBLIC_CORRECTION_TURNSTILE_SITEKEY?.trim();
  return key || undefined;
}

/**
 * Derive the "currently published value" hints from the facility detail the
 * profile already loaded. No second API call, and never from user input or the
 * URL — these are server-side truth shown read-only in the form.
 */
export function publishedCorrectionValues(facility: FacilityDetail): PublishedCorrectionValues {
  return {
    facility_subtype: facility.facility_subtype,
    ownership: facility.ownership,
    ownership_type: facility.ownership_type,
    operator_type: facility.operator_type,
    record_status: facility.record_status,
  };
}

export interface CorrectionFormValues {
  attribute_name: string;
  proposed_value: string;
  reason: string;
  evidence_url: string;
}

export type CorrectionFieldErrors = Partial<Record<keyof CorrectionFormValues, string>>;

function isAllowlisted(code: string): code is CorrectionAttribute {
  return CORRECTION_ATTRIBUTES.some((attribute) => attribute.code === code);
}

export function validateCorrection(values: CorrectionFormValues): CorrectionFieldErrors {
  const errors: CorrectionFieldErrors = {};
  if (!isAllowlisted(values.attribute_name)) {
    errors.attribute_name = "Choose a field from the list.";
  }
  if (!values.proposed_value.trim()) {
    errors.proposed_value = "Enter the value you believe should be published.";
  } else if (values.proposed_value.trim().length > CORRECTION_PROPOSED_MAX) {
    errors.proposed_value = `Keep the proposed value under ${CORRECTION_PROPOSED_MAX} characters.`;
  }
  if (!values.reason.trim()) {
    errors.reason = "Explain why this value should change.";
  } else if (values.reason.trim().length > CORRECTION_REASON_MAX) {
    errors.reason = `Keep the reason under ${CORRECTION_REASON_MAX} characters.`;
  }
  const evidence = values.evidence_url.trim();
  if (evidence) {
    try {
      const parsed = new URL(evidence);
      if (parsed.protocol !== "https:") errors.evidence_url = "Use a public https:// URL.";
    } catch {
      errors.evidence_url = "Enter a complete public https:// URL, or leave this blank.";
    }
    if (evidence.length > CORRECTION_URL_MAX) {
      errors.evidence_url = "That URL is too long.";
    }
  }
  return errors;
}

export interface CorrectionIntakeSuccess {
  id: string;
  status: string;
  facility_id: string;
  attribute_name: string;
  observed_value: string | null;
  created_at: string;
  message: string;
}

export interface CorrectionSubmission {
  facility_id: string;
  attribute_name: CorrectionAttribute;
  proposed_value: string;
  reason: string;
  evidence_url?: string;
  turnstile_token?: string;
}

export type IntakeResult =
  | { ok: true; value: CorrectionIntakeSuccess }
  | { ok: false; code: string; message: string };

/** Flat error envelope used by the whole API (`{code, message, details, request_id}`). */
const ERROR_MESSAGES: Record<string, string> = {
  intake_disabled: "Correction intake is not available in this deployment.",
  facility_not_found: "This facility could not be found. Refresh the page and try again.",
  invalid_attribute: "That field cannot be reported here. Choose a field from the list.",
  turnstile_failed: "Verification did not complete. Please try again.",
  validation_error: "Check the fields and try again; values must meet the length rules.",
  rate_limit_exceeded: "Too many submissions. Please wait a few minutes and try again.",
};

export function intakeErrorMessage(code: string): string {
  return ERROR_MESSAGES[code] ?? "We could not submit your correction. Please try again.";
}

/**
 * Plain POST: `/intake/corrections` is not part of the versioned client schema,
 * so there is no generated type to reuse. The API is the only gate that matters;
 * the web flag only decides whether to show the form.
 */
export async function submitCorrection(
  payload: CorrectionSubmission,
  init?: { signal?: AbortSignal },
): Promise<IntakeResult> {
  const apiUrl = apiBaseUrl();
  let response: Response;
  try {
    response = await fetch(`${apiUrl}/intake/corrections`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal: init?.signal,
    });
  } catch {
    return {
      ok: false,
      code: "network_error",
      message: "We could not reach the intake service. Please try again.",
    };
  }

  const body = (await response.json().catch(() => null)) as
    | (Partial<CorrectionIntakeSuccess> & { code?: string })
    | null;
  if (response.ok && body?.id) return { ok: true, value: body as CorrectionIntakeSuccess };
  const code = body?.code ?? "request_failed";
  return { ok: false, code, message: intakeErrorMessage(code) };
}

"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { AlertTriangle } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input, Label, Select } from "@/components/ui/input";
import { titleCase } from "@/lib/format";
import {
  CORRECTION_ATTRIBUTES,
  CORRECTION_PROPOSED_MAX,
  CORRECTION_REASON_MAX,
  CORRECTION_URL_MAX,
  correctionTurnstileSiteKey,
  isCorrectionIntakeEnabled,
  submitCorrection,
  validateCorrection,
  type CorrectionAttribute,
  type CorrectionFieldErrors,
  type PublishedCorrectionValues,
} from "@/lib/intake";

// Build-time gates. Nothing renders and nothing is posted unless the web flag
// is explicitly "true"; Turnstile is only wired when a site key is configured.
const INTAKE_ENABLED = isCorrectionIntakeEnabled();
const TURNSTILE_SITEKEY = correctionTurnstileSiteKey();
const TURNSTILE_SCRIPT_ID = "pf-turnstile-script";
const TURNSTILE_SCRIPT_SRC =
  "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";

type TurnstileWidget = {
  render: (
    container: HTMLElement,
    options: {
      sitekey: string;
      callback: (token: string) => void;
      "expired-callback"?: () => void;
      "error-callback"?: () => void;
    },
  ) => string;
  reset: (widgetId?: string) => void;
};

declare global {
  interface Window {
    turnstile?: TurnstileWidget;
  }
}

interface CorrectionFormProps {
  /** Canonical id or slug from the facility detail already loaded by the page. */
  facilityId: string;
  /** Read-only published values for allowlisted attributes, supplied by the server. */
  currentValues?: PublishedCorrectionValues;
}

type SubmitStatus =
  | { kind: "idle" }
  | { kind: "pending"; message: string }
  | { kind: "success"; message: string }
  | { kind: "error"; message: string };

/**
 * Anonymous correction intake. Deliberately collects no name, email, or
 * contact field; the API owns storage, rate limits, and the publication gate.
 */
export function CorrectionForm({ facilityId, currentValues = {} }: CorrectionFormProps) {
  // Keep the guard outside the stateful body so hooks are never conditional.
  if (!INTAKE_ENABLED) return null;
  return <CorrectionFormFields facilityId={facilityId} currentValues={currentValues} />;
}

function CorrectionFormFields({ facilityId, currentValues }: Required<CorrectionFormProps>) {
  const [attribute, setAttribute] = useState("");
  const [proposedValue, setProposedValue] = useState("");
  const [reason, setReason] = useState("");
  const [evidenceUrl, setEvidenceUrl] = useState("");
  const [fieldErrors, setFieldErrors] = useState<CorrectionFieldErrors>({});
  const [status, setStatus] = useState<SubmitStatus>({ kind: "idle" });
  const [turnstileToken, setTurnstileToken] = useState<string | null>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const widgetHostRef = useRef<HTMLDivElement>(null);
  const widgetIdRef = useRef<string | null>(null);

  useEffect(() => {
    if (!TURNSTILE_SITEKEY) return;
    let cancelled = false;

    const renderWidget = () => {
      if (cancelled || !widgetHostRef.current || !window.turnstile || widgetIdRef.current) return;
      widgetIdRef.current = window.turnstile.render(widgetHostRef.current, {
        sitekey: TURNSTILE_SITEKEY,
        callback: (token) => setTurnstileToken(token),
        "expired-callback": () => setTurnstileToken(null),
        "error-callback": () =>
          setStatus({ kind: "error", message: "Verification could not load. Please try again." }),
      });
    };

    if (window.turnstile) {
      renderWidget();
      return () => {
        cancelled = true;
      };
    }

    const existing = document.getElementById(TURNSTILE_SCRIPT_ID) as HTMLScriptElement | null;
    const script =
      existing ??
      Object.assign(document.createElement("script"), {
        id: TURNSTILE_SCRIPT_ID,
        src: TURNSTILE_SCRIPT_SRC,
        async: true,
        defer: true,
      });
    script.addEventListener("load", renderWidget);
    const onError = () =>
      setStatus({ kind: "error", message: "Verification could not load. Please try again." });
    script.addEventListener("error", onError);
    if (!existing) document.head.appendChild(script);

    return () => {
      cancelled = true;
      script.removeEventListener("load", renderWidget);
      script.removeEventListener("error", onError);
    };
  }, []);

  const selected = CORRECTION_ATTRIBUTES.find((item) => item.code === attribute);
  const observed = attribute ? currentValues[attribute as CorrectionAttribute] : undefined;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = {
      attribute_name: attribute,
      proposed_value: proposedValue.trim(),
      reason: reason.trim(),
      evidence_url: evidenceUrl.trim(),
    };
    const errors = validateCorrection(values);
    setFieldErrors(errors);

    const firstInvalid = (
      ["attribute_name", "proposed_value", "reason", "evidence_url"] as const
    ).find((field) => errors[field]);
    if (firstInvalid) {
      setStatus({ kind: "error", message: "Check the highlighted fields and try again." });
      formRef.current?.querySelector<HTMLElement>(`[name="${firstInvalid}"]`)?.focus();
      return;
    }
    if (TURNSTILE_SITEKEY && !turnstileToken) {
      setStatus({ kind: "error", message: "Complete verification before submitting." });
      return;
    }

    setStatus({ kind: "pending", message: "Submitting your correction for review…" });
    void submitCorrection({
      facility_id: facilityId,
      attribute_name: attribute as CorrectionAttribute,
      proposed_value: values.proposed_value,
      reason: values.reason,
      evidence_url: values.evidence_url || undefined,
      turnstile_token: TURNSTILE_SITEKEY ? (turnstileToken ?? undefined) : undefined,
    }).then((result) => {
      if (result.ok) {
        setAttribute("");
        setProposedValue("");
        setReason("");
        setEvidenceUrl("");
        setFieldErrors({});
        setTurnstileToken(null);
        if (widgetIdRef.current) window.turnstile?.reset(widgetIdRef.current);
        setStatus({
          kind: "success",
          message: "Submitted for review. No public data was changed.",
        });
        return;
      }
      setStatus({ kind: "error", message: result.message });
      if (result.code === "turnstile_failed") {
        setTurnstileToken(null);
        if (widgetIdRef.current) window.turnstile?.reset(widgetIdRef.current);
      }
    });
  }

  return (
    <form
      ref={formRef}
      noValidate
      onSubmit={handleSubmit}
      className="mt-[30px] border-t border-[#cecece] pt-[30px]"
      aria-labelledby="correction-form-title"
    >
      <h3 id="correction-form-title" className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">
        Suggest a correction
      </h3>
      <p className="mb-[15px] font-sans text-[19px] leading-[25px] text-[#484949]">
        Anonymous intake for a published field value. Nothing you enter here edits the registry.
      </p>

      <Alert tone="warning" className="mt-4">
        <AlertTitle className="flex items-center gap-2">
          <AlertTriangle aria-hidden="true" className="size-4" />
          Privacy notice
        </AlertTitle>
        <AlertDescription>
          Do not include personal, patient, learner, or restricted source data. We do not ask for a
          name, email address, or any contact detail. A person reviews each submission against
          official evidence before any change is published.
        </AlertDescription>
      </Alert>

      <div className="mt-[20px] space-y-[20px]">
        <div>
          <Label htmlFor="correction-attribute">Field to correct</Label>
          <Select
            id="correction-attribute"
            name="attribute_name"
            value={attribute}
            onChange={(event) => {
              setAttribute(event.target.value);
              setFieldErrors((previous) => ({ ...previous, attribute_name: undefined }));
            }}
            aria-describedby="correction-attribute-help"
            aria-invalid={Boolean(fieldErrors.attribute_name)}
          >
            <option value="">Select a field…</option>
            {CORRECTION_ATTRIBUTES.map((item) => (
              <option key={item.code} value={item.code}>
                {item.label}
              </option>
            ))}
          </Select>
          <p id="correction-attribute-help" className="mb-0 mt-[5px] font-sans text-[19px] leading-[25px] text-[#484949]">
            These are field names on this record, not a list of valid values.
          </p>
          {fieldErrors.attribute_name ? (
            <p className="mb-0 mt-[5px] font-sans text-[19px] font-bold leading-[25px] text-destructive">
              {fieldErrors.attribute_name}
            </p>
          ) : null}
        </div>

        {selected ? (
          <div className="border-l-[10px] border-[#cecece] bg-white p-[15px]">
            <p className="mb-0 font-sans text-[19px] font-bold leading-[25px]">Currently published value</p>
            <p className="mb-0 mt-[5px] break-words font-sans text-[19px] leading-[25px]">
              {observed ? titleCase(observed) : "Not published"}
            </p>
          </div>
        ) : null}

        <div>
          <Label htmlFor="correction-proposed-value">Proposed value</Label>
          <Input
            id="correction-proposed-value"
            name="proposed_value"
            type="text"
            maxLength={CORRECTION_PROPOSED_MAX}
            value={proposedValue}
            onChange={(event) => {
              setProposedValue(event.target.value);
              setFieldErrors((previous) => ({ ...previous, proposed_value: undefined }));
            }}
            aria-describedby="correction-proposed-value-help"
            aria-invalid={Boolean(fieldErrors.proposed_value)}
          />
          <p
            id="correction-proposed-value-help"
            className="mb-0 mt-[5px] font-sans text-[19px] leading-[25px] text-[#484949]"
          >
            Maximum {CORRECTION_PROPOSED_MAX} characters. Use the official value, not a guess.
          </p>
          {fieldErrors.proposed_value ? (
            <p className="mb-0 mt-[5px] font-sans text-[19px] font-bold leading-[25px] text-destructive">
              {fieldErrors.proposed_value}
            </p>
          ) : null}
        </div>

        <div>
          <Label htmlFor="correction-reason">Why should it change?</Label>
          <textarea
            id="correction-reason"
            name="reason"
            rows={4}
            maxLength={CORRECTION_REASON_MAX}
            value={reason}
            onChange={(event) => {
              setReason(event.target.value);
              setFieldErrors((previous) => ({ ...previous, reason: undefined }));
            }}
            aria-describedby="correction-reason-help"
            aria-invalid={Boolean(fieldErrors.reason)}
            className="mt-0 block min-h-24 w-full border-2 border-[#0b0c0c] bg-white px-[5px] py-[10px] font-sans text-[19px] leading-[25px] text-[#0b0c0c] placeholder:text-[#858686] focus-visible:outline-[3px] focus-visible:outline-[#1d70b8] focus-visible:outline-offset-0 focus-visible:shadow-[inset_0_0_0_2px_#0b0c0c]"
          />
          <p id="correction-reason-help" className="mb-0 mt-[5px] font-sans text-[19px] leading-[25px] text-[#484949]">
            Maximum {CORRECTION_REASON_MAX} characters. Name the source release or official
            document you rely on, without pasting restricted text.
          </p>
          {fieldErrors.reason ? (
            <p className="mb-0 mt-[5px] font-sans text-[19px] font-bold leading-[25px] text-destructive">{fieldErrors.reason}</p>
          ) : null}
        </div>

        <div>
          <Label htmlFor="correction-evidence-url">Evidence URL (optional)</Label>
          <Input
            id="correction-evidence-url"
            name="evidence_url"
            type="url"
            inputMode="url"
            maxLength={CORRECTION_URL_MAX}
            value={evidenceUrl}
            onChange={(event) => {
              setEvidenceUrl(event.target.value);
              setFieldErrors((previous) => ({ ...previous, evidence_url: undefined }));
            }}
            placeholder="https://…"
            aria-describedby="correction-evidence-url-help"
            aria-invalid={Boolean(fieldErrors.evidence_url)}
          />
          <p
            id="correction-evidence-url-help"
            className="mb-0 mt-[5px] font-sans text-[19px] leading-[25px] text-[#484949]"
          >
            A public https:// official document. Leave blank if you have none.
          </p>
          {fieldErrors.evidence_url ? (
            <p className="mb-0 mt-[5px] font-sans text-[19px] font-bold leading-[25px] text-destructive">
              {fieldErrors.evidence_url}
            </p>
          ) : null}
        </div>

        {TURNSTILE_SITEKEY ? (
          <div>
            <p className="mb-[10px] font-sans text-[19px] font-bold leading-[25px]">Verification</p>
            {/* Turnstile replaces this host with an iframe from challenges.cloudflare.com. */}
            <div ref={widgetHostRef} aria-label="Bot verification" />
          </div>
        ) : null}
      </div>

      {/* One polite live region covers pending, success, and every flat error code. */}
      <div aria-live="polite" aria-atomic="true" className="mt-[20px] min-h-6 font-sans text-[19px] leading-[25px]">
        {status.kind === "pending" ? (
          <p className="text-muted-foreground">{status.message}</p>
        ) : status.kind === "success" ? (
          <Alert tone="success">
            <AlertDescription>{status.message}</AlertDescription>
          </Alert>
        ) : status.kind === "error" ? (
          <Alert tone="danger">
            <AlertDescription>{status.message}</AlertDescription>
          </Alert>
        ) : null}
      </div>

      <Button type="submit" variant="primary" className="mt-[20px]" disabled={status.kind === "pending"}>
        {status.kind === "pending" ? "Submitting…" : "Submit correction"}
      </Button>
    </form>
  );
}

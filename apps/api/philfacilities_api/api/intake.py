"""Anonymous correction intake — the API's only write surface.

This is deliberately outside ``/v1``. The public data contract stays read-only;
this route records a *suggestion* in an internal review queue and never changes
canonical or public data. Intake is disabled unless explicitly enabled, and is
rate-limited separately from the general API.
"""

from __future__ import annotations

import hashlib
import threading
import time
from collections import defaultdict, deque
from typing import Annotated
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from philfacilities_core.db.models import CorrectionSuggestion
from philfacilities_core.domain.corrections import CORRECTABLE_ATTRIBUTES
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..errors import ApiError
from ..pagination import request_id as get_request_id
from ..schemas import CorrectionIntakeIn, CorrectionIntakeOut
from .common import get_public_facility

router = APIRouter(tags=["intake"])

TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


class _IntakeLimiter:
    """In-process fixed-window limiter for the write surface only.

    The general API limiter is method-agnostic but shares one budget with reads;
    an anonymous write route needs a much smaller one. The per-process caveat
    documented in SECURITY.md still applies at the edge.
    """

    MAX_TRACKED_CLIENTS = 20_000

    def __init__(self) -> None:
        self._windows: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int) -> bool:
        now = time.monotonic()
        with self._lock:
            if len(self._windows) > self.MAX_TRACKED_CLIENTS:
                stale = [
                    name
                    for name, window in self._windows.items()
                    if not window or now - window[-1] > 60
                ]
                for name in stale:
                    del self._windows[name]
                while len(self._windows) > self.MAX_TRACKED_CLIENTS:
                    self._windows.pop(next(iter(self._windows)))
            window = self._windows[key]
            while window and now - window[0] > 60:
                window.popleft()
            if len(window) >= limit:
                return False
            window.append(now)
            return True


_limiter = _IntakeLimiter()


def _turnstile_ok(token: str | None, secret: str) -> bool:
    """Fail closed when verification is configured but cannot be completed."""

    if not secret:
        return True
    if not token:
        return False
    try:
        response = httpx.post(
            TURNSTILE_VERIFY_URL,
            data={"secret": secret, "response": token},
            timeout=5.0,
        )
        return response.is_success and bool(response.json().get("success"))
    except Exception:
        return False


def _is_http_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _out(suggestion: CorrectionSuggestion, message: str) -> CorrectionIntakeOut:
    return CorrectionIntakeOut(
        id=suggestion.id,
        status=suggestion.status,
        facility_id=suggestion.facility_id,
        attribute_name=suggestion.attribute_name,
        observed_value=suggestion.observed_value,
        created_at=suggestion.created_at,
        message=message,
    )


@router.post(
    "/intake/corrections",
    response_model=CorrectionIntakeOut,
    status_code=201,
    summary="Submit an anonymous correction suggestion",
    description=(
        "Records a suggestion in an internal review queue. A submission is not "
        "authoritative evidence and never changes public data. A maintainer must "
        "verify an official source before any change is applied. No name, email, "
        "or other personal data is collected."
    ),
)
def submit_correction(
    request: Request,
    payload: CorrectionIntakeIn,
    db: Annotated[Session, Depends(get_db)],
):
    settings = get_settings()
    if not settings.correction_intake_enabled:
        raise ApiError(
            404,
            "intake_disabled",
            "Correction intake is not enabled on this deployment.",
        )

    client = request.client.host if request.client else "unknown"
    if not _limiter.allow(client, settings.correction_rate_limit_per_minute):
        request_id = get_request_id(request)
        return JSONResponse(
            status_code=429,
            content={
                "code": "rate_limit_exceeded",
                "message": "Too many correction submissions. Retry after the current window.",
                "details": {
                    "limit": settings.correction_rate_limit_per_minute,
                    "window_seconds": 60,
                },
                "request_id": request_id,
            },
            headers={
                "Retry-After": "60",
                "X-RateLimit-Limit": str(settings.correction_rate_limit_per_minute),
                "X-RateLimit-Remaining": "0",
            },
        )

    if not _turnstile_ok(payload.turnstile_token, settings.correction_turnstile_secret):
        raise ApiError(400, "turnstile_failed", "Bot verification failed. Please try again.")

    attribute = payload.attribute_name.strip()
    if attribute not in CORRECTABLE_ATTRIBUTES:
        raise ApiError(
            400,
            "invalid_attribute",
            "That field cannot be proposed as a correction. Names, coordinates, "
            "inclusion class, publication status, and operational status are not editable.",
            {"allowed": sorted(CORRECTABLE_ATTRIBUTES)},
        )

    evidence_url = (payload.evidence_url or "").strip() or None
    if evidence_url is not None and not _is_http_url(evidence_url):
        raise ApiError(
            422,
            "validation_error",
            "evidence_url must be an http or https URL.",
            [{"loc": ["body", "evidence_url"], "msg": "Invalid URL."}],
        )

    # Reuse the detail endpoint's gate: a slug/alias resolves and a non-public
    # facility returns the same 404 as everywhere else in the API.
    facility = get_public_facility(db, payload.facility_id)
    value = getattr(facility, attribute, None)
    observed_value = None if value is None else str(value)
    proposed_value = payload.proposed_value.strip()
    dedupe_key = hashlib.sha256(
        f"{facility.id}|{attribute}|{proposed_value}|{evidence_url or ''}".encode()
    ).hexdigest()

    duplicate = db.scalar(
        select(CorrectionSuggestion).where(CorrectionSuggestion.dedupe_key == dedupe_key)
    )
    if duplicate is not None:
        return _out(
            duplicate,
            "This correction has already been received and is awaiting review.",
        )

    suggestion = CorrectionSuggestion(
        facility_id=facility.id,
        attribute_name=attribute,
        observed_value=observed_value,
        proposed_value=proposed_value,
        reason=payload.reason.strip(),
        evidence_url=evidence_url,
        dedupe_key=dedupe_key,
        status="pending",
    )
    db.add(suggestion)
    try:
        db.commit()
    except IntegrityError:
        # A concurrent duplicate submission won the unique-key race.
        db.rollback()
        duplicate = db.scalar(
            select(CorrectionSuggestion).where(CorrectionSuggestion.dedupe_key == dedupe_key)
        )
        if duplicate is not None:
            return _out(
                duplicate,
                "This correction has already been received and is awaiting review.",
            )
        raise
    db.refresh(suggestion)
    return _out(
        suggestion,
        "Received. A maintainer will review this against official evidence; no public "
        "data was changed by this submission.",
    )

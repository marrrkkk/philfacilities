"""Normalize legacy facility_subtype values, then constrain to the taxonomy union.

Audit (2026-12-10, var/reports/facility-subtype-reconciliation-2026-12-10.md):
52 legacy values on 12,436 facilities sit outside the taxonomy union — case
variants of existing codes, NHFR provider-role/service dumps, NHA
project-status values, and junk ('yes', 'centre'). This migration remaps
each onto its canonical taxonomy subtype in place (facility_subtype is a
derived canonical field; the source-supplied values remain preserved in
raw payloads and attribute assertions), then adds the check constraint so
the union is DB-enforced. Downgrade drops the constraint only; the remap is
deliberately irreversible (precedent: 0035 purge).

Revision ID: 0047_facility_subtype_constraint
Revises: 0046_coverage_scope_constraint
Create Date: 2026-12-10
"""

from __future__ import annotations

from alembic import op
from philfacilities_core.domain.taxonomy import FACILITY_SUBTYPES
from sqlalchemy import text

revision = "0047_facility_subtype_constraint"
down_revision = "0046_coverage_scope_constraint"
branch_labels = None
depends_on = None

# (legacy DB value, canonical taxonomy subtype)
REMAP = [
    ("hospital", "HOSPITAL"),
    ("pharmacy", "PHARMACY"),
    ("clinic", "CLINIC"),
    ("Barangay_Health_Station", "BARANGAY_HEALTH_STATION"),
    ("dialysis", "DIALYSIS_CENTER"),
    ("blood_bank", "BLOOD_CENTER"),
    ("blood_donation", "BLOOD_CENTER"),
    ("birthing_centre", "BIRTHING_HOME"),
    ("COMMUNITY_CENTRE", "COMMUNITY_CENTER"),
    ("MUSEUM", "OTHER_MUSEUM"),
    ("SOCIAL_WELFARE_FACILITY", "OTHER_SOCIAL_WELFARE_FACILITY"),
    ("COMPLETED_PROJECT", "OTHER_HOUSING_FACILITY"),
    ("DONATED_AREA", "OTHER_HOUSING_FACILITY"),
    ("IDLE_PROPERTY", "OTHER_HOUSING_FACILITY"),
    ("LANDHOLDINGS", "OTHER_HOUSING_FACILITY"),
    ("NHA_PROPERTY_CANCELLED", "OTHER_HOUSING_FACILITY"),
    ("WITH_ONGOING_PROJECT", "OTHER_HOUSING_FACILITY"),
    ("Primary_Health_Care_Center", "OTHER_HEALTH_FACILITY"),
    ("primary_Health_Care", "OTHER_HEALTH_FACILITY"),
    ("health_center", "OTHER_HEALTH_FACILITY"),
    ("community_health_center", "OTHER_HEALTH_FACILITY"),
    ("health and medical clinic", "OTHER_HEALTH_FACILITY"),
    ("medical_clinic", "OTHER_HEALTH_FACILITY"),
    ("vaccination_centre", "OTHER_HEALTH_FACILITY"),
    ("hospice", "OTHER_HEALTH_FACILITY"),
    ("rehabilitation", "OTHER_HEALTH_FACILITY"),
    ("veterinary", "OTHER_HEALTH_FACILITY"),
    ("dentist", "OTHER_HEALTH_FACILITY"),
    ("doctor", "OTHER_HEALTH_FACILITY"),
    ("doctors", "OTHER_HEALTH_FACILITY"),
    ("midwife", "OTHER_HEALTH_FACILITY"),
    ("optometrist", "OTHER_HEALTH_FACILITY"),
    ("audiologist", "OTHER_HEALTH_FACILITY"),
    ("occupational_therapist", "OTHER_HEALTH_FACILITY"),
    ("physiotherapist", "OTHER_HEALTH_FACILITY"),
    ("speech_therapist", "OTHER_HEALTH_FACILITY"),
    ("psychotherapist", "OTHER_HEALTH_FACILITY"),
    ("paramedic", "OTHER_HEALTH_FACILITY"),
    ("health_aide", "OTHER_HEALTH_FACILITY"),
    ("community_health_worker", "OTHER_HEALTH_FACILITY"),
    ("community_healthcare_worker", "OTHER_HEALTH_FACILITY"),
    ("counselling", "OTHER_HEALTH_FACILITY"),
    ("first_aid", "OTHER_HEALTH_FACILITY"),
    ("sample_collection", "OTHER_HEALTH_FACILITY"),
    ("puericulture", "OTHER_HEALTH_FACILITY"),
    ("doctor_and_pharmacy", "OTHER_HEALTH_FACILITY"),
    ("office_and_rescue", "OTHER_HEALTH_FACILITY"),
    ("otorhinolaryngology-head_and_neck_surgery_specialty_clinic", "OTHER_HEALTH_FACILITY"),
    ("alternative", "OTHER_HEALTH_FACILITY"),
    ("centre", "OTHER_HEALTH_FACILITY"),
    ("services", "OTHER_HEALTH_FACILITY"),
    ("yes", "OTHER_HEALTH_FACILITY"),
]


def upgrade() -> None:
    bind = op.get_bind()
    for legacy, canonical in REMAP:
        bind.execute(
            text(
                "UPDATE core.facilities SET facility_subtype = :canonical "
                "WHERE facility_subtype = :legacy"
            ),
            {"canonical": canonical, "legacy": legacy},
        )
    check = "facility_subtype IN ({})".format(", ".join(repr(v) for v in FACILITY_SUBTYPES))
    op.create_check_constraint(op.f("facility_subtype_allowed"), "facilities", check, schema="core")


def downgrade() -> None:
    op.drop_constraint(op.f("facility_subtype_allowed"), "facilities", schema="core", type_="check")

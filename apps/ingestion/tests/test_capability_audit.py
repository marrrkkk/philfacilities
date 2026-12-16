import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "capability_audit.py"
_spec = importlib.util.spec_from_file_location("capability_audit", _SCRIPT)
assert _spec is not None and _spec.loader is not None
capability_audit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(capability_audit)


def test_summarize_reports_fill_ratios_and_zero_for_empty_field() -> None:
    rows = [
        {
            "facility_type_detail": "Hospital",
            "service_capability": "",
            "licensing_status": "Licensed",
        },
        {
            "facility_type_detail": "Dialysis Clinic",
            "service_capability": None,
            "licensing_status": "",
        },
        {"facility_type_detail": "", "service_capability": "  ", "licensing_status": "Licensed"},
    ]
    result = {entry["field"]: entry for entry in capability_audit.summarize(rows)}
    assert result["facility_type_detail"]["non_null"] == 2
    assert result["facility_type_detail"]["total"] == 3
    assert result["facility_type_detail"]["fill_ratio"] == 2 / 3
    assert result["service_capability"]["non_null"] == 0
    assert result["service_capability"]["fill_ratio"] == 0.0


def test_summarize_flags_values_that_encode_absence() -> None:
    rows = [
        {"facility_type_detail": "Not available"},
        {"facility_type_detail": "Hospital"},
    ]
    result = {entry["field"]: entry for entry in capability_audit.summarize(rows)}
    assert result["facility_type_detail"]["encodes_absence"] is True
    assert result["facility_type_detail"]["absence_values"] == ["Not available"]

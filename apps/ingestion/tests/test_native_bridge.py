"""Pure-Python encoders and native parity for the ingestion fast path."""

from __future__ import annotations

import hashlib
import json
import struct
import uuid

from philfacilities_ingest import native


def test_copy_frames_match_postgres_binary_format() -> None:
    assert native.pg_copy_header() == b"PGCOPY\n\xff\r\n\0" + b"\x00" * 8
    assert native.pg_truncator() == b"\xff\xff"
    row = native.pg_copy_row([native.encode_int4(7), None, native.encode_text("ab")])
    assert row == (
        struct.pack("!h", 3)
        + struct.pack("!i", 4)
        + struct.pack("!i", 7)
        + struct.pack("!i", -1)
        + struct.pack("!i", 2)
        + b"ab"
    )


def test_jsonb_and_hash_keep_python_contract() -> None:
    payload = {"b": 2, "a": "é ñ"}
    canonical = b'{"a":"\\u00e9 \\u00f1","b":2}'
    assert native.canonical_json_bytes(payload) == canonical
    assert native.jsonb_bytes(payload) == b"\x01" + canonical
    assert native.canonical_hash(payload) == hashlib.sha256(canonical).hexdigest()


def test_float_payloads_stay_on_python_path_even_with_native() -> None:
    # ryu and Python repr disagree on exponent padding; hashes must not churn.
    payload = {"ratio": 1e-07}
    assert (
        native.canonical_json_bytes(payload)
        == json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    )


def test_ewkb_point_and_uuid7() -> None:
    assert native.ewkb_point(121.0, 14.5) == b"\x01" + struct.pack(
        "<IIdd", 0x20000001, 4326, 121.0, 14.5
    )
    value = native.uuid7()
    assert isinstance(value, uuid.UUID)
    assert value.version == 7


def test_native_parity_when_extension_is_built() -> None:
    if not native.HAS_NATIVE:
        return
    payloads = [
        {"b": 2, "a": 1},
        {"z": [1, {"y": True, "x": None}], "a": "é ñ 🏥"},
        {"leading": "0001", "n": -12, "flag": False},
    ]
    for payload in payloads:
        expected = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
        ).hexdigest()
        assert native.canonical_hash(payload) == expected
        assert native.jsonb_bytes(payload) == b"\x01" + native.canonical_json_bytes(payload)
    assert native.jsonb_bytes({"a": 1}) == b'\x01{"a":1}'
    assert native.ewkb_point(121.0, 14.5) == b"\x01" + struct.pack(
        "<IIdd", 0x20000001, 4326, 121.0, 14.5
    )
    assert native.pg_copy_row([None]) == struct.pack("!h", 1) + struct.pack("!i", -1)

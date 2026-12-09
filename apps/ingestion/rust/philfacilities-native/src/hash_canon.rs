//! Deterministic canonical JSON and SHA-256 provenance hashing.
//!
//! Python's ``json.dumps(value, sort_keys=True, separators=(",", ":"))`` is the
//! existing contract for ``raw_record_hash``. This module reproduces the
//! important parts of that contract in a single pass: sorted object keys,
//! compact separators, Python-style ``\\uXXXX`` escaping, and hardware-accelerated
//! SHA-256 (SHA-NI where the CPU exposes it).
//!
//! Python values that need ``default=str`` are not representable as JSON and
//! remain on the Python fallback path; this module operates on JSON values.

use serde_json::Value;
use sha2::{Digest, Sha256};

fn push_hex_escape(output: &mut Vec<u8>, code: u32) {
    output.extend_from_slice(b"\\u");
    for shift in [12, 8, 4, 0] {
        let nibble = ((code >> shift) & 0x0F) as u8;
        output.push(if nibble < 10 {
            b'0' + nibble
        } else {
            b'a' + nibble - 10
        });
    }
}

/// Append a JSON string escaped the way Python's `json.dumps` escapes it.
fn push_json_string(value: &str, output: &mut Vec<u8>) {
    output.push(b'"');
    for character in value.chars() {
        match character {
            '"' => output.extend_from_slice(b"\\\""),
            '\\' => output.extend_from_slice(b"\\\\"),
            '\u{08}' => output.extend_from_slice(b"\\b"),
            '\u{0C}' => output.extend_from_slice(b"\\f"),
            '\n' => output.extend_from_slice(b"\\n"),
            '\r' => output.extend_from_slice(b"\\r"),
            '\t' => output.extend_from_slice(b"\\t"),
            other if (other as u32) < 0x20 || (other as u32) > 0x7E => {
                let code = other as u32;
                if code <= 0xFFFF {
                    push_hex_escape(output, code);
                } else {
                    let scalar = code - 0x1_0000;
                    push_hex_escape(output, 0xD800 + (scalar >> 10));
                    push_hex_escape(output, 0xDC00 + (scalar & 0x3FF));
                }
            }
            other => output.push(other as u8),
        }
    }
    output.push(b'"');
}

/// Serialize a JSON value with sorted keys and no insignificant whitespace.
pub fn canonical_json(value: &Value) -> Vec<u8> {
    let mut output = Vec::new();
    push_canonical(value, &mut output);
    output
}

fn push_canonical(value: &Value, output: &mut Vec<u8>) {
    match value {
        Value::Null => output.extend_from_slice(b"null"),
        Value::Bool(true) => output.extend_from_slice(b"true"),
        Value::Bool(false) => output.extend_from_slice(b"false"),
        Value::Number(number) => output.extend_from_slice(number.to_string().as_bytes()),
        Value::String(text) => push_json_string(text, output),
        Value::Array(items) => {
            output.push(b'[');
            for (index, item) in items.iter().enumerate() {
                if index > 0 {
                    output.push(b',');
                }
                push_canonical(item, output);
            }
            output.push(b']');
        }
        Value::Object(map) => {
            output.push(b'{');
            let mut keys: Vec<&String> = map.keys().collect();
            keys.sort_unstable();
            for (index, key) in keys.iter().enumerate() {
                if index > 0 {
                    output.push(b',');
                }
                push_json_string(key, output);
                output.push(b':');
                // serde_json::Map is a BTreeMap by default; indexing keeps this
                // correct if a future build enables preserve_order.
                push_canonical(&map[*key], output);
            }
            output.push(b'}');
        }
    }
}

/// SHA-256 of the canonical JSON bytes, as lowercase hex.
pub fn canonical_hash(value: &Value) -> String {
    let digest = Sha256::digest(canonical_json(value));
    let mut text = String::with_capacity(64);
    for byte in digest {
        text.push(char::from_digit((byte >> 4) as u32, 16).expect("hex nibble"));
        text.push(char::from_digit((byte & 0x0F) as u32, 16).expect("hex nibble"));
    }
    text
}

/// PostgreSQL `jsonb` binary value: one version byte followed by JSON bytes.
pub fn jsonb_binary(value: &Value) -> Vec<u8> {
    let mut bytes = Vec::with_capacity(1 + 64);
    bytes.push(0x01);
    bytes.extend_from_slice(&canonical_json(value));
    bytes
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn canonical_json_sorts_keys_and_escapes_like_python() {
        let value: Value =
            serde_json::from_str(r#"{"z":1,"a":"é ñ\n","nested":{"b":true,"a":null}}"#)
                .expect("valid JSON");
        let json = String::from_utf8(canonical_json(&value)).expect("utf8");
        assert_eq!(
            json,
            r#"{"a":"\u00e9 \u00f1\n","nested":{"a":null,"b":true},"z":1}"#
        );
    }

    #[test]
    fn canonical_hash_matches_python_vector() {
        let value: Value = serde_json::from_str(r#"{"b":2,"a":1}"#).expect("valid JSON");
        // sha256('{"a":1,"b":2}')
        assert_eq!(
            canonical_hash(&value),
            "43258cff783fe7036d8a43033f830adfc60ec037382473548ac742b888292777"
        );
    }

    #[test]
    fn jsonb_binary_starts_with_version_one() {
        let value: Value = serde_json::from_str(r#"{"x":1}"#).expect("valid JSON");
        assert_eq!(jsonb_binary(&value), b"\x01{\"x\":1}");
    }

    #[test]
    fn surrogate_pairs_fold_non_bmp() {
        let value: Value = serde_json::from_str(r#""🏥""#).expect("valid JSON");
        let json = String::from_utf8(canonical_json(&value)).expect("utf8");
        assert_eq!(json, r#""\ud83c\udfe5""#);
    }
}

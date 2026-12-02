//! PostgreSQL binary `COPY` frame encoders.
//!
//! Every frame uses big-endian lengths exactly as the frontend/backend protocol
//! requires. Field payloads are already in PostgreSQL's binary representation:
//! UUIDs are raw 16-byte big-endian values, integers/floats are big-endian,
//! `jsonb` is a 0x01 version byte followed by JSON text, and PostGIS geography
//! values are little-endian EWKB points with SRID 4326. Building EWKB here
//! removes both Python `WKTElement` strings and server-side WKT parsing.

/// 11-byte signature plus the i32 zero flags field and i32 zero extension length.
pub const PG_COPY_HEADER: &[u8; 19] = b"PGCOPY\n\xff\r\n\0\x00\x00\x00\x00\x00\x00\x00\x00";

pub const TRUNCATOR: &[u8; 2] = &[0xFF, 0xFF];

/// Build one `COPY` data row. `None` encodes a SQL NULL (`-1` length).
pub fn copy_row(fields: &[Option<Vec<u8>>]) -> Vec<u8> {
    let mut row = Vec::new();
    row.extend_from_slice(&(fields.len() as i16).to_be_bytes());
    for field in fields {
        match field {
            None => row.extend_from_slice(&(-1i32).to_be_bytes()),
            Some(bytes) => {
                let length = i32::try_from(bytes.len()).expect("COPY field larger than 2 GiB");
                row.extend_from_slice(&length.to_be_bytes());
                row.extend_from_slice(bytes);
            }
        }
    }
    row
}

pub fn encode_text(value: &str) -> Vec<u8> {
    value.as_bytes().to_vec()
}

pub fn encode_uuid(bytes: &[u8; 16]) -> Vec<u8> {
    bytes.to_vec()
}

pub fn encode_int4(value: i32) -> Vec<u8> {
    value.to_be_bytes().to_vec()
}

pub fn encode_int8(value: i64) -> Vec<u8> {
    value.to_be_bytes().to_vec()
}

pub fn encode_float8(value: f64) -> Vec<u8> {
    value.to_be_bytes().to_vec()
}

pub fn encode_bool(value: bool) -> Vec<u8> {
    vec![u8::from(value)]
}

/// PostgreSQL `jsonb` v1 binary payload (the COPY length prefix is separate).
pub fn encode_jsonb(json: &[u8]) -> Vec<u8> {
    let mut bytes = Vec::with_capacity(json.len() + 1);
    bytes.push(0x01);
    bytes.extend_from_slice(json);
    bytes
}

/// Little-endian EWKB `POINT` with an explicit SRID (PostGIS geography/geometry).
pub fn ewkb_point_with_srid(longitude: f64, latitude: f64, srid: u32) -> Vec<u8> {
    let mut bytes = Vec::with_capacity(25);
    bytes.push(1); // little endian
    // WKB point type with the EWKB SRID-present flag (0x20000000) OR-ed in.
    bytes.extend_from_slice(&0x2000_0001u32.to_le_bytes());
    bytes.extend_from_slice(&srid.to_le_bytes());
    bytes.extend_from_slice(&longitude.to_le_bytes());
    bytes.extend_from_slice(&latitude.to_le_bytes());
    bytes
}

/// The registry always stores points in WGS84 (EPSG:4326).
pub fn ewkb_point(longitude: f64, latitude: f64) -> Vec<u8> {
    ewkb_point_with_srid(longitude, latitude, 4326)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn header_is_the_protocol_signature() {
        assert_eq!(PG_COPY_HEADER.len(), 19);
        assert_eq!(&PG_COPY_HEADER[..11], b"PGCOPY\n\xff\r\n\0");
        assert_eq!(&PG_COPY_HEADER[11..], &[0u8; 8]);
    }

    #[test]
    fn row_encodes_field_count_lengths_and_nulls() {
        let row = copy_row(&[
            Some(encode_int4(7)),
            None,
            Some(encode_text("ab")),
        ]);
        let mut expected = Vec::new();
        expected.extend_from_slice(&3i16.to_be_bytes());
        expected.extend_from_slice(&4i32.to_be_bytes());
        expected.extend_from_slice(&7i32.to_be_bytes());
        expected.extend_from_slice(&(-1i32).to_be_bytes());
        expected.extend_from_slice(&2i32.to_be_bytes());
        expected.extend_from_slice(b"ab");
        assert_eq!(row, expected);
    }

    #[test]
    fn jsonb_payload_has_version_prefix() {
        assert_eq!(encode_jsonb(b"{\"a\":1}"), b"\x01{\"a\":1}");
    }

    #[test]
    fn ewkb_point_matches_postgis_binary_layout() {
        let bytes = ewkb_point(121.0, 14.5);
        assert_eq!(bytes.len(), 25);
        assert_eq!(bytes[0], 1);
        assert_eq!(&bytes[1..5], &0x2000_0001u32.to_le_bytes());
        assert_eq!(&bytes[5..9], &4326u32.to_le_bytes());
        assert_eq!(&bytes[9..17], &121.0f64.to_le_bytes());
        assert_eq!(&bytes[17..], &14.5f64.to_le_bytes());
    }

    #[test]
    fn uuid_is_the_raw_sixteen_bytes() {
        let bytes = [0x01, 0x23, 0x45, 0x67, 0x89, 0xAB, 0xCD, 0xEF, 0, 1, 2, 3, 4, 5, 6, 7];
        assert_eq!(encode_uuid(&bytes), bytes);
    }
}

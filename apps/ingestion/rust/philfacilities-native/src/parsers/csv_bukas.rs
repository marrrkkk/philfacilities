//! Streaming CSV normalizer for wide agency exports (DepEd Project Bukas).
//!
//! Python's `csv.DictReader` and the Rust `csv` crate follow the same RFC 4180
//! rules for quoted cells, embedded commas and CRLF. The only source-specific
//! detail is the UTF-8 BOM, stripped here just as `utf-8-sig` does in Python.
//! Rows are emitted as compact JSON objects with a `_source_row` ordinal so
//! the adapter can reproduce `csv_row:N` references without a second pass.

use std::io::Cursor;

use csv::{Reader, StringRecord};

pub struct RowStream {
    reader: Reader<Cursor<Vec<u8>>>,
    headers: StringRecord,
    ordinal: usize,
}

impl RowStream {
    pub fn new(content: &[u8]) -> Result<Self, String> {
        let bytes = content
            .strip_prefix(&[0xEF, 0xBB, 0xBF])
            .unwrap_or(content)
            .to_vec();
        let mut reader = csv::ReaderBuilder::new()
            .has_headers(true)
            .flexible(false)
            .from_reader(Cursor::new(bytes));
        let headers = reader.headers().map_err(|error| error.to_string())?.clone();
        Ok(Self {
            reader,
            headers,
            ordinal: 1,
        })
    }

    pub fn next_row(&mut self) -> Result<Option<String>, String> {
        let mut record = StringRecord::new();
        if !self
            .reader
            .read_record(&mut record)
            .map_err(|error| error.to_string())?
        {
            return Ok(None);
        }
        self.ordinal += 1;
        let mut object = serde_json::Map::new();
        for (header, value) in self.headers.iter().zip(record.iter()) {
            object.insert(
                header.to_owned(),
                serde_json::Value::String(value.to_owned()),
            );
        }
        object.insert(
            "_source_row".to_owned(),
            serde_json::Value::from(self.ordinal),
        );
        Ok(Some(
            serde_json::to_string(&serde_json::Value::Object(object))
                .expect("JSON serialization is infallible"),
        ))
    }

    pub fn next_batch(&mut self, size: usize) -> Result<Vec<String>, String> {
        let mut rows = Vec::with_capacity(size);
        for _ in 0..size {
            match self.next_row()? {
                Some(row) => rows.push(row),
                None => break,
            }
        }
        Ok(rows)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn quoted_cells_and_bom_are_preserved() {
        let content = b"\xef\xbb\xbfschool_id,school_name\n000001,\"A, B School\"\n";
        let mut stream = RowStream::new(content).expect("valid CSV");
        let row: serde_json::Value =
            serde_json::from_str(&stream.next_row().unwrap().unwrap()).unwrap();
        assert_eq!(row["school_id"], "000001");
        assert_eq!(row["school_name"], "A, B School");
        assert_eq!(row["_source_row"], 2);
    }
}

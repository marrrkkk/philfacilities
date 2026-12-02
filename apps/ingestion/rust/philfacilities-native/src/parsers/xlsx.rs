//! Cell-type-preserving XLSX reader for wide registry exports.
//!
//! `calamine` avoids openpyxl's per-cell Python objects. Values are converted
//! to JSON scalars with the same types openpyxl exposes (integers stay
//! integers, strings stay strings, blanks stay null), which is what preserves
//! PSGC leading zeros and the distinction between missing and zero.

use std::path::Path;

use calamine::{open_workbook_auto, Data, Range, Reader};

fn cell_value(data: &Data) -> serde_json::Value {
    match data {
        Data::Empty => serde_json::Value::Null,
        Data::Int(value) => serde_json::Value::from(*value),
        // openpyxl returns `int` for whole numbers even when the XLSX stores
        // them as numeric cells. Match that so hashes do not diverge on a type
        // that carries no information (0 vs 0.0).
        Data::Float(value) if value.fract() == 0.0 && value.is_finite() => {
            serde_json::Value::from(*value as i64)
        }
        Data::Float(value) => serde_json::Number::from_f64(*value)
            .map(serde_json::Value::Number)
            .unwrap_or(serde_json::Value::Null),
        Data::String(value) => serde_json::Value::String(value.clone()),
        Data::Bool(value) => serde_json::Value::Bool(*value),
        Data::DateTime(value) => serde_json::Value::String(value.to_string()),
        Data::DateTimeIso(value) | Data::DurationIso(value) => {
            serde_json::Value::String(value.clone())
        }
        Data::Error(value) => serde_json::Value::String(value.to_string()),
    }
}

fn header_name(data: &Data) -> String {
    match data {
        Data::Empty => String::new(),
        Data::String(value) => value.trim().to_owned(),
        Data::Int(value) => value.to_string(),
        Data::Float(value) => value.to_string(),
        Data::Bool(value) => value.to_string(),
        Data::DateTime(value) => value.to_string(),
        Data::DateTimeIso(value) | Data::DurationIso(value) => value.clone(),
        Data::Error(value) => value.to_string(),
    }
}

/// Streaming view over one worksheet, yielding one JSON object per row.
pub struct RowStream {
    range: Range<Data>,
    columns: Vec<String>,
    indices: Vec<usize>,
    position: usize,
}

impl RowStream {
    pub fn new(path: &Path, columns: Vec<String>) -> Result<Self, String> {
        let mut workbook = open_workbook_auto(path).map_err(|error| error.to_string())?;
        let sheet = workbook
            .sheet_names()
            .first()
            .cloned()
            .ok_or_else(|| "XLSX workbook has no worksheets".to_owned())?;
        let range = workbook
            .worksheet_range(&sheet)
            .map_err(|error| error.to_string())?;
        drop(workbook);

        let mut rows = range.rows();
        let header = rows
            .next()
            .ok_or_else(|| "XLSX workbook is empty".to_owned())?;
        let names: Vec<String> = header.iter().map(header_name).collect();
        let mut indices = Vec::with_capacity(columns.len());
        for name in &columns {
            let index = names
                .iter()
                .position(|candidate| candidate == name)
                .ok_or_else(|| format!("XLSX column {name:?} is missing"))?;
            indices.push(index);
        }

        Ok(Self {
            range,
            columns,
            indices,
            position: 1, // row 1 is the header
        })
    }

    /// Yield up to `size` rows in one Python crossing.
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

    pub fn next_row(&mut self) -> Result<Option<String>, String> {
        while self.position < self.range.height() {
            let row = self.position;
            self.position += 1;
            let empty = (0..self.range.width())
                .all(|column| matches!(self.range.get((row, column)), None | Some(Data::Empty)));
            if empty {
                continue;
            }
            let mut object = serde_json::Map::new();
            object.insert("_xlsx_row".to_owned(), serde_json::Value::from(row + 1));
            for (name, index) in self.columns.iter().zip(&self.indices) {
                object.insert(
                    name.clone(),
                    self.range
                        .get((row, *index))
                        .map(cell_value)
                        .unwrap_or(serde_json::Value::Null),
                );
            }
            return Ok(Some(
                serde_json::to_string(&serde_json::Value::Object(object))
                    .expect("JSON serialization is infallible"),
            ));
        }
        Ok(None)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cell_types_are_preserved() {
        assert_eq!(cell_value(&Data::Empty), serde_json::Value::Null);
        assert_eq!(cell_value(&Data::Int(0)), serde_json::Value::from(0));
        assert_eq!(
            cell_value(&Data::String("0102800000".to_owned())),
            serde_json::Value::String("0102800000".to_owned())
        );
        assert_eq!(cell_value(&Data::Bool(true)), serde_json::Value::Bool(true));
    }

    #[test]
    fn header_names_are_trimmed() {
        assert_eq!(
            header_name(&Data::String(" Bed Capacity ".to_owned())),
            "Bed Capacity"
        );
    }
}

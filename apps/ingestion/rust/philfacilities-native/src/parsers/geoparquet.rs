//! Column-pruned, row-streaming GeoParquet reader.
//!
//! The HOT/OSM exports carry a large binary `geom` column that the existing
//! Python adapter reads only to drop. A `ProjectionMask` excludes it (and any
//! other unrequested column) before pages are decoded, so the reader never
//! materialises WKB geometry. Rows are yielded as compact JSON objects with
//! the same values pyarrow's `to_pylist()` produces.

use std::fs::File;
use std::path::Path;

use arrow_array::{
    array::{
        Array, BooleanArray, Float32Array, Float64Array, Int32Array, Int64Array, StructArray,
        UInt32Array, UInt64Array,
    },
    RecordBatch, StringArray,
};
use parquet::arrow::arrow_reader::{ParquetRecordBatchReader, ParquetRecordBatchReaderBuilder};
use parquet::arrow::ProjectionMask;

fn number(value: f64) -> serde_json::Value {
    serde_json::Number::from_f64(value)
        .map(serde_json::Value::Number)
        .unwrap_or(serde_json::Value::Null)
}

/// Convert one Arrow cell to the JSON value Python sees for that cell.
pub fn cell_value(array: &dyn Array, index: usize) -> serde_json::Value {
    if array.is_null(index) {
        return serde_json::Value::Null;
    }
    if let Some(values) = array.as_any().downcast_ref::<StringArray>() {
        return serde_json::Value::String(values.value(index).to_owned());
    }
    if let Some(values) = array.as_any().downcast_ref::<Float64Array>() {
        return number(values.value(index));
    }
    if let Some(values) = array.as_any().downcast_ref::<Float32Array>() {
        return number(values.value(index) as f64);
    }
    if let Some(values) = array.as_any().downcast_ref::<Int64Array>() {
        return serde_json::Value::from(values.value(index));
    }
    if let Some(values) = array.as_any().downcast_ref::<Int32Array>() {
        return serde_json::Value::from(values.value(index));
    }
    if let Some(values) = array.as_any().downcast_ref::<UInt64Array>() {
        return serde_json::Value::from(values.value(index));
    }
    if let Some(values) = array.as_any().downcast_ref::<UInt32Array>() {
        return serde_json::Value::from(values.value(index));
    }
    if let Some(values) = array.as_any().downcast_ref::<BooleanArray>() {
        return serde_json::Value::Bool(values.value(index));
    }
    if let Some(values) = array.as_any().downcast_ref::<StructArray>() {
        let mut object = serde_json::Map::new();
        for (field, child) in values.fields().iter().zip(values.columns()) {
            object.insert(field.name().to_owned(), cell_value(child.as_ref(), index));
        }
        return serde_json::Value::Object(object);
    }
    // Unknown physical types are surfaced, never silently dropped: a schema
    // change must be visible to the parity harness instead of losing data.
    serde_json::Value::String(format!("<unsupported arrow type {:?}>", array.data_type()))
}

fn row_json(batch: &RecordBatch, row: usize, ordinal: usize, columns: &[String]) -> String {
    let mut object = serde_json::Map::new();
    // Source-row ordinal is provenance, not a GeoParquet column: it lets the
    // adapter reproduce `row_reference=parquet_row:N` without a second pass.
    object.insert(
        "_source_row".to_owned(),
        serde_json::Value::from(ordinal + 1),
    );
    for name in columns {
        if let Some(array) = batch.column_by_name(name) {
            object.insert(name.clone(), cell_value(array.as_ref(), row));
        }
    }
    serde_json::to_string(&serde_json::Value::Object(object))
        .expect("JSON serialization is infallible")
}

/// Column names in file order (use this to verify required columns exist).
pub fn column_names(path: &Path) -> Result<Vec<String>, String> {
    let file = File::open(path).map_err(|error| error.to_string())?;
    let builder =
        ParquetRecordBatchReaderBuilder::try_new(file).map_err(|error| error.to_string())?;
    Ok(builder
        .schema()
        .fields()
        .iter()
        .map(|field| field.name().clone())
        .collect())
}

/// Build a reader that decodes only `columns`, with a bounded batch size.
pub fn build_reader(
    path: &Path,
    columns: &[String],
    batch_size: usize,
) -> Result<ParquetRecordBatchReader, String> {
    let file = File::open(path).map_err(|error| error.to_string())?;
    let builder =
        ParquetRecordBatchReaderBuilder::try_new(file).map_err(|error| error.to_string())?;
    let all = column_names(path)?;
    let mut indices = Vec::with_capacity(columns.len());
    for name in columns {
        let position = all
            .iter()
            .position(|candidate| candidate == name)
            .ok_or_else(|| format!("GeoParquet column {name:?} is missing"))?;
        indices.push(position);
    }
    let mask = ProjectionMask::roots(builder.parquet_schema(), indices);
    builder
        .with_projection(mask)
        .with_batch_size(batch_size)
        .build()
        .map_err(|error| error.to_string())
}

/// State for the Python-visible streaming iterator.
pub struct RowStream {
    reader: ParquetRecordBatchReader,
    columns: Vec<String>,
    batch: Option<RecordBatch>,
    position: usize,
    ordinal: usize,
}

impl RowStream {
    pub fn new(path: &Path, columns: Vec<String>, batch_size: usize) -> Result<Self, String> {
        let reader = build_reader(path, &columns, batch_size)?;
        Ok(Self {
            reader,
            columns,
            batch: None,
            position: 0,
            ordinal: 0,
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
        loop {
            if let Some(batch) = &self.batch {
                if self.position < batch.num_rows() {
                    let row = row_json(batch, self.position, self.ordinal, &self.columns);
                    self.ordinal += 1;
                    self.position += 1;
                    return Ok(Some(row));
                }
            }
            match self.reader.next() {
                Some(Ok(batch)) => {
                    self.batch = Some(batch);
                    self.position = 0;
                }
                Some(Err(error)) => return Err(error.to_string()),
                None => return Ok(None),
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use arrow_array::{ArrayRef, Float64Array, StringArray, StructArray};
    use arrow_schema::{DataType, Field, Fields};
    use std::sync::Arc;

    #[test]
    fn bbox_struct_and_null_are_preserved() {
        let names = Arc::new(StringArray::from(vec![Some("way/1"), None])) as ArrayRef;
        let xmin = Arc::new(Float64Array::from(vec![Some(121.5), None])) as ArrayRef;
        let fields = Fields::from(vec![Field::new("xmin", DataType::Float64, true)]);
        let bbox = StructArray::new(fields, vec![xmin], None);
        assert_eq!(
            cell_value(&names, 0),
            serde_json::Value::String("way/1".to_owned())
        );
        assert_eq!(cell_value(&names, 1), serde_json::Value::Null);
        let value = cell_value(&bbox, 0);
        assert_eq!(value["xmin"], serde_json::Value::from(121.5));
    }

    #[test]
    fn unsupported_types_are_visible() {
        // An explicit marker prevents a future column type from being dropped
        // silently during native ingestion.
        let values = arrow_array::Date32Array::from(vec![1]);
        assert!(cell_value(&values, 0)
            .as_str()
            .unwrap()
            .contains("unsupported"));
    }
}

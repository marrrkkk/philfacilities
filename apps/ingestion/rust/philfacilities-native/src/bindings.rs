//! PyO3 surface. Enabled only for `maturin` builds (`--features python`).

use crate::{hash_canon, pg_binary, uuid7};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;
use serde_json::Value;

fn parse(value: &str) -> PyResult<Value> {
    serde_json::from_str(value).map_err(|error| PyValueError::new_err(error.to_string()))
}

#[pyfunction]
pub fn canonical_json(value: &str) -> PyResult<String> {
    let parsed = parse(value)?;
    String::from_utf8(hash_canon::canonical_json(&parsed))
        .map_err(|error| PyValueError::new_err(error.to_string()))
}

#[pyfunction]
pub fn canonical_hash(value: &str) -> PyResult<String> {
    Ok(hash_canon::canonical_hash(&parse(value)?))
}

#[pyfunction]
pub fn jsonb_bytes<'py>(py: Python<'py>, value: &str) -> PyResult<Bound<'py, PyBytes>> {
    Ok(PyBytes::new(py, &hash_canon::jsonb_binary(&parse(value)?)))
}

#[pyfunction]
pub fn pg_copy_header<'py>(py: Python<'py>) -> Bound<'py, PyBytes> {
    PyBytes::new(py, pg_binary::PG_COPY_HEADER)
}

#[pyfunction]
pub fn pg_truncator<'py>(py: Python<'py>) -> Bound<'py, PyBytes> {
    PyBytes::new(py, pg_binary::TRUNCATOR)
}

#[pyfunction]
pub fn pg_copy_row<'py>(
    py: Python<'py>,
    fields: Vec<Option<Vec<u8>>>,
) -> Bound<'py, PyBytes> {
    let references: Vec<Option<Vec<u8>>> = fields;
    PyBytes::new(py, &pg_binary::copy_row(&references))
}

#[pyfunction]
pub fn ewkb_point<'py>(py: Python<'py>, longitude: f64, latitude: f64) -> Bound<'py, PyBytes> {
    PyBytes::new(py, &pg_binary::ewkb_point(longitude, latitude))
}

#[pyfunction(name = "uuid7")]
pub fn new_uuid7() -> String {
    uuid7::uuid7_string()
}

#[pyfunction]
pub fn geoparquet_columns(path: &str) -> PyResult<Vec<String>> {
    crate::parsers::geoparquet::column_names(std::path::Path::new(path))
        .map_err(PyValueError::new_err)
}

#[pyfunction]
#[pyo3(signature = (path, columns, batch_size=None))]
pub fn geoparquet_rows(
    path: &str,
    columns: Vec<String>,
    batch_size: Option<usize>,
) -> PyResult<crate::PyGeoParquetRows> {
    let stream = crate::parsers::geoparquet::RowStream::new(
        std::path::Path::new(path),
        columns,
        batch_size.unwrap_or(8192),
    )
    .map_err(PyValueError::new_err)?;
    Ok(crate::PyGeoParquetRows {
        inner: std::sync::Mutex::new(stream),
    })
}

#[pyfunction]
#[pyo3(signature = (path, columns, batch_size=None, rows_per_batch=2048))]
pub fn geoparquet_batches(
    path: &str,
    columns: Vec<String>,
    batch_size: Option<usize>,
    rows_per_batch: usize,
) -> PyResult<crate::PyGeoParquetBatches> {
    let stream = crate::parsers::geoparquet::RowStream::new(
        std::path::Path::new(path),
        columns,
        batch_size.unwrap_or(8192),
    )
    .map_err(PyValueError::new_err)?;
    Ok(crate::PyGeoParquetBatches {
        inner: std::sync::Mutex::new(stream),
        rows_per_batch: rows_per_batch.max(1),
    })
}

#[pyfunction]
#[pyo3(signature = (path, columns, rows_per_batch=2048))]
pub fn xlsx_batches(
    path: &str,
    columns: Vec<String>,
    rows_per_batch: usize,
) -> PyResult<crate::PyXlsxBatches> {
    let stream = crate::parsers::xlsx::RowStream::new(std::path::Path::new(path), columns)
        .map_err(PyValueError::new_err)?;
    Ok(crate::PyXlsxBatches {
        inner: std::sync::Mutex::new(stream),
        rows_per_batch: rows_per_batch.max(1),
    })
}

#[pyfunction]
pub fn pdf_table_rows(content: &[u8], lib_path: &str) -> PyResult<Vec<String>> {
    crate::parsers::pdf::table_rows(content, lib_path).map_err(PyValueError::new_err)
}

#[pyfunction]
pub fn pdf_rect_boxes(content: &[u8], lib_path: &str) -> PyResult<Vec<(f32, f32, f32, f32)>> {
    crate::parsers::pdf::rect_boxes(content, lib_path).map_err(PyValueError::new_err)
}

#[pyfunction]
pub fn pdf_text_lines(content: &[u8], lib_path: &str) -> PyResult<Vec<String>> {
    crate::parsers::pdf::text_lines(content, lib_path).map_err(PyValueError::new_err)
}

#[pyfunction]
pub fn html_table_rows(content: &[u8]) -> PyResult<(Vec<String>, Vec<String>)> {
    crate::parsers::html_tables::parse_first_table(content).map_err(PyValueError::new_err)
}

#[pyfunction]
#[pyo3(signature = (content, rows_per_batch=2048))]
pub fn bukas_rows(
    content: &[u8],
    rows_per_batch: usize,
) -> PyResult<crate::PyCsvBatches> {
    let stream = crate::parsers::csv_bukas::RowStream::new(content).map_err(PyValueError::new_err)?;
    Ok(crate::PyCsvBatches {
        inner: std::sync::Mutex::new(stream),
        rows_per_batch: rows_per_batch.max(1),
    })
}

#[pyfunction]
pub fn xlsx_rows(path: &str, columns: Vec<String>) -> PyResult<crate::PyXlsxRows> {
    let stream = crate::parsers::xlsx::RowStream::new(std::path::Path::new(path), columns)
        .map_err(PyValueError::new_err)?;
    Ok(crate::PyXlsxRows {
        inner: std::sync::Mutex::new(stream),
    })
}

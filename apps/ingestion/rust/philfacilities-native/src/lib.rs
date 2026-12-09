//! Native encoders for the PhilFacilities ingestion pipeline.
//!
//! The Python extension is a thin, zero-copy-at-the-boundary view over these
//! primitives. All `SourceAdapter` contracts remain in Python; the native crate
//! only supplies deterministic encodings that are otherwise CPU-bound in the
//! bulk path (canonical hashing, UUIDv7, PostgreSQL binary COPY frames, JSONB,
//! and EWKB points).

pub mod hash_canon;
pub mod parsers;
pub mod pg_binary;
pub mod uuid7;

#[cfg(feature = "python")]
mod bindings;

#[cfg(feature = "python")]
use std::sync::Mutex;

#[cfg(feature = "python")]
use parsers::{csv_bukas, geoparquet, xlsx};

#[cfg(feature = "python")]
#[pyclass(name = "GeoParquetRows")]
pub struct PyGeoParquetRows {
    inner: Mutex<geoparquet::RowStream>,
}

#[cfg(feature = "python")]
#[pymethods]
impl PyGeoParquetRows {
    fn __iter__(slf: PyRef<'_, Self>) -> PyRef<'_, Self> {
        slf
    }

    fn __next__(slf: PyRefMut<'_, Self>) -> PyResult<Option<String>> {
        let mut stream = slf.inner.lock().expect("GeoParquet row stream poisoned");
        stream
            .next_row()
            .map_err(pyo3::exceptions::PyValueError::new_err)
    }
}

#[cfg(feature = "python")]
#[pyclass(name = "GeoParquetBatches")]
pub struct PyGeoParquetBatches {
    inner: Mutex<geoparquet::RowStream>,
    rows_per_batch: usize,
}

#[cfg(feature = "python")]
#[pymethods]
impl PyGeoParquetBatches {
    fn __iter__(slf: PyRef<'_, Self>) -> PyRef<'_, Self> {
        slf
    }

    fn __next__(slf: PyRefMut<'_, Self>, py: pyo3::Python<'_>) -> PyResult<Option<Vec<String>>> {
        let rows_per_batch = slf.rows_per_batch;
        let inner = &slf.inner;
        // Parquet decoding does not need the GIL. Release it so other ingest
        // stages can run while a large row group is decompressed.
        let rows = py
            .allow_threads(move || {
                let mut stream = inner.lock().expect("GeoParquet batch stream poisoned");
                stream.next_batch(rows_per_batch)
            })
            .map_err(pyo3::exceptions::PyValueError::new_err)?;
        Ok(if rows.is_empty() { None } else { Some(rows) })
    }
}

#[cfg(feature = "python")]
#[pyclass(name = "CsvBatches")]
pub struct PyCsvBatches {
    inner: Mutex<csv_bukas::RowStream>,
    rows_per_batch: usize,
}

#[cfg(feature = "python")]
#[pymethods]
impl PyCsvBatches {
    fn __iter__(slf: PyRef<'_, Self>) -> PyRef<'_, Self> {
        slf
    }

    fn __next__(slf: PyRefMut<'_, Self>, py: pyo3::Python<'_>) -> PyResult<Option<Vec<String>>> {
        let rows_per_batch = slf.rows_per_batch;
        let inner = &slf.inner;
        let rows = py
            .allow_threads(move || {
                let mut stream = inner.lock().expect("CSV batch stream poisoned");
                stream.next_batch(rows_per_batch)
            })
            .map_err(pyo3::exceptions::PyValueError::new_err)?;
        Ok(if rows.is_empty() { None } else { Some(rows) })
    }
}

#[cfg(feature = "python")]
#[pyclass(name = "XlsxRows")]
pub struct PyXlsxRows {
    inner: Mutex<xlsx::RowStream>,
}

#[cfg(feature = "python")]
#[pymethods]
impl PyXlsxRows {
    fn __iter__(slf: PyRef<'_, Self>) -> PyRef<'_, Self> {
        slf
    }

    fn __next__(slf: PyRefMut<'_, Self>) -> PyResult<Option<String>> {
        let mut stream = slf.inner.lock().expect("XLSX row stream poisoned");
        stream
            .next_row()
            .map_err(pyo3::exceptions::PyValueError::new_err)
    }
}

#[cfg(feature = "python")]
#[pyclass(name = "XlsxBatches")]
pub struct PyXlsxBatches {
    inner: Mutex<xlsx::RowStream>,
    rows_per_batch: usize,
}

#[cfg(feature = "python")]
#[pymethods]
impl PyXlsxBatches {
    fn __iter__(slf: PyRef<'_, Self>) -> PyRef<'_, Self> {
        slf
    }

    fn __next__(slf: PyRefMut<'_, Self>, py: pyo3::Python<'_>) -> PyResult<Option<Vec<String>>> {
        let rows_per_batch = slf.rows_per_batch;
        let inner = &slf.inner;
        let rows = py
            .allow_threads(move || {
                let mut stream = inner.lock().expect("XLSX batch stream poisoned");
                stream.next_batch(rows_per_batch)
            })
            .map_err(pyo3::exceptions::PyValueError::new_err)?;
        Ok(if rows.is_empty() { None } else { Some(rows) })
    }
}

#[cfg(feature = "python")]
use pyo3::prelude::*;

#[cfg(feature = "python")]
#[pymodule]
fn philfacilities_native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    use pyo3::types::PyBytes;

    module.add_function(wrap_pyfunction!(bindings::canonical_json, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::canonical_hash, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::jsonb_bytes, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::pg_copy_header, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::pg_copy_row, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::pg_truncator, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::ewkb_point, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::new_uuid7, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::geoparquet_columns, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::geoparquet_rows, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::geoparquet_batches, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::xlsx_rows, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::xlsx_batches, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::bukas_rows, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::html_table_rows, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::pdf_text_lines, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::pdf_rect_boxes, module)?)?;
    module.add_function(wrap_pyfunction!(bindings::pdf_table_rows, module)?)?;
    module.add_class::<PyGeoParquetRows>()?;
    module.add_class::<PyGeoParquetBatches>()?;
    module.add_class::<PyXlsxRows>()?;
    module.add_class::<PyXlsxBatches>()?;
    module.add_class::<PyCsvBatches>()?;

    let py = module.py();
    module.add(
        "PG_COPY_HEADER",
        PyBytes::new(py, pg_binary::PG_COPY_HEADER),
    )?;
    module.add("PG_TRUNCATOR", PyBytes::new(py, pg_binary::TRUNCATOR))?;
    Ok(())
}

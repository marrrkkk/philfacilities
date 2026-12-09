//! Bounded readers for the two widest preserved source formats.
//!
//! Both readers expose one compact JSON object per source row. They do not
//! perform source-specific classification: that remains in the Python adapter
//! so all existing validation, rights, and golden-replay behaviour is intact.
//! The readers prune columns/cells before decoding and yield rows one at a
//! time so peak memory is independent of release size.

pub mod csv_bukas;
pub mod geoparquet;
pub mod html_tables;
pub mod pdf;
pub mod pdf_tables;
pub mod xlsx;

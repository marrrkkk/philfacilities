//! Bounded PDFium text extraction used to validate native PDF handling.
//!
//! The production PhilHealth adapter still relies on pdfplumber's ruled-table
//! geometry. This extractor provides the character-level foundation for a
//! future table parser: it loads the same libpdfium binary bundled with
//! pypdfium2, clusters characters into visual lines, and releases each page's
//! text object immediately so peak memory stays bounded by one page.

use std::sync::OnceLock;

use pdfium_render::prelude::*;

use super::pdf_tables::{rows_from_geometry, Edge, Glyph};

static PDFIUM: OnceLock<Pdfium> = OnceLock::new();

fn pdfium(lib_path: &str) -> Result<&'static Pdfium, String> {
    if PDFIUM.get().is_none() {
        let bindings = Pdfium::bind_to_library(lib_path).map_err(|error| error.to_string())?;
        let _ = PDFIUM.set(Pdfium::new(bindings));
    }
    PDFIUM
        .get()
        .ok_or_else(|| "PDFium bindings unavailable".to_owned())
}

/// Extract axis-aligned path bounding boxes in top-left PDF coordinates.
///
/// These correspond to pdfplumber's `page.rects` and are the edges from which
/// ruled-table cells are derived. Converting y to top-left space here lets a
/// parity harness compare native and pdfplumber geometry directly.
pub fn rect_boxes(content: &[u8], lib_path: &str) -> Result<Vec<(f32, f32, f32, f32)>, String> {
    let engine = pdfium(lib_path)?;
    let document = engine
        .load_pdf_from_byte_slice(content, None)
        .map_err(|error| error.to_string())?;
    let mut boxes = Vec::new();
    for page in document.pages().iter() {
        let height = page.height().value;
        for object in page.objects().iter() {
            let Some(path) = object.as_path_object() else {
                continue;
            };
            let mut xs = Vec::new();
            let mut ys = Vec::new();
            for segment in path.segments().iter() {
                let (x, y) = segment.point();
                xs.push(x.value);
                ys.push(y.value);
            }
            if xs.len() < 3 {
                continue;
            }
            let (x0, x1) = (
                xs.iter().fold(f32::INFINITY, |a, b| a.min(*b)),
                xs.iter().fold(f32::NEG_INFINITY, |a, b| a.max(*b)),
            );
            let (y0, y1) = (
                ys.iter().fold(f32::INFINITY, |a, b| a.min(*b)),
                ys.iter().fold(f32::NEG_INFINITY, |a, b| a.max(*b)),
            );
            // pdfplumber keeps sub-point hairlines (vertical rules are ~0.84pt
            // wide), so do not discard thin rectangles.
            if x1 - x0 > 0.05 && y1 - y0 > 0.05 {
                boxes.push((x0, height - y1, x1, height - y0));
            }
        }
    }
    Ok(boxes)
}

/// Reconstruct ruled-table cell arrays from rectangle edges and characters.
///
/// pdfplumber builds cells by intersecting the edges of `page.rects`; native
/// rect extraction already matches those rectangles exactly. This applies the
/// same edge-intersection rule, then assigns characters whose centres fall
/// inside each cell.
pub fn table_rows(content: &[u8], lib_path: &str) -> Result<Vec<String>, String> {
    let engine = pdfium(lib_path)?;
    let document = engine
        .load_pdf_from_byte_slice(content, None)
        .map_err(|error| error.to_string())?;
    let mut encoded = Vec::new();
    for (page_index, page) in document.pages().iter().enumerate() {
        let page_height = page.height().value;
        let mut edges: Vec<Edge> = Vec::new();
        for object in page.objects().iter() {
            let Some(path) = object.as_path_object() else {
                continue;
            };
            let mut points = Vec::new();
            for segment in path.segments().iter() {
                let (x, y) = segment.point();
                points.push((x.value, y.value));
            }
            if points.len() < 3 {
                continue;
            }
            let x0 = points.iter().fold(f32::INFINITY, |a, p| a.min(p.0));
            let x1 = points.iter().fold(f32::NEG_INFINITY, |a, p| a.max(p.0));
            let y0 = points.iter().fold(f32::INFINITY, |a, p| a.min(p.1));
            let y1 = points.iter().fold(f32::NEG_INFINITY, |a, p| a.max(p.1));
            if x1 - x0 <= 0.05 || y1 - y0 <= 0.05 {
                continue;
            }
            let (top, bottom) = (page_height - y1, page_height - y0);
            edges.push(Edge {
                vertical: true,
                x0,
                x1: x0,
                top,
                bottom,
            });
            edges.push(Edge {
                vertical: true,
                x0: x1,
                x1,
                top,
                bottom,
            });
            edges.push(Edge {
                vertical: false,
                x0,
                x1,
                top,
                bottom: top,
            });
            edges.push(Edge {
                vertical: false,
                x0,
                x1,
                top: bottom,
                bottom,
            });
        }

        let text = page.text().map_err(|error| error.to_string())?;
        let mut glyphs = Vec::new();
        for character in text.chars().iter() {
            let Some(glyph) = character.unicode_char() else {
                continue;
            };
            // PDFium maps a dash-like glyph to U+0002 in these PDFs;
            // pdfplumber renders it as a hyphen.
            let glyph = if glyph == '\u{0002}' { '-' } else { glyph };
            if glyph.is_control() {
                continue;
            }
            let Ok(bounds) = character.loose_bounds() else {
                continue;
            };
            glyphs.push(Glyph {
                x: (bounds.left().value + bounds.right().value) / 2.0,
                y: page_height - (bounds.bottom().value + bounds.top().value) / 2.0,
                width: (bounds.right().value - bounds.left().value).abs(),
                text: glyph,
            });
        }

        let rows = rows_from_geometry(edges, glyphs);
        for (row_index, row) in rows.into_iter().enumerate() {
            encoded.push(
                serde_json::to_string(
                    &serde_json::json!({"page": page_index + 1, "row": row_index, "cells": row}),
                )
                .expect("JSON serialization is infallible"),
            );
        }
    }
    Ok(encoded)
}

pub fn text_lines(content: &[u8], lib_path: &str) -> Result<Vec<String>, String> {
    let engine = pdfium(lib_path)?;
    let document = engine
        .load_pdf_from_byte_slice(content, None)
        .map_err(|error| error.to_string())?;
    let mut lines = Vec::new();
    for page in document.pages().iter() {
        let text = page.text().map_err(|error| error.to_string())?;
        let mut characters: Vec<(f32, f32, char)> = Vec::new();
        for character in text.chars().iter() {
            if let (Some(glyph), Ok(origin)) = (character.unicode_char(), character.origin()) {
                characters.push((origin_y(&origin), origin_x(&origin), glyph));
            }
        }
        // PDFium's y origin increases upward, so reverse it for reading order.
        characters.sort_by(|left, right| {
            right
                .0
                .partial_cmp(&left.0)
                .unwrap_or(std::cmp::Ordering::Equal)
                .then_with(|| {
                    left.1
                        .partial_cmp(&right.1)
                        .unwrap_or(std::cmp::Ordering::Equal)
                })
        });
        // Bucket by y before sorting within a line. The chars arrive sorted by
        // (y, x); interleaved baselines from adjacent rows must not be merged
        // into a single line just because one pair happens to be close.
        let mut grouped: Vec<(i32, Vec<(f32, char)>)> = Vec::new();
        for (y, x, glyph) in characters {
            let bucket = (y / 2.0).round() as i32;
            if let Some(last) = grouped.last_mut() {
                if last.0 == bucket {
                    last.1.push((x, glyph));
                    continue;
                }
            }
            grouped.push((bucket, vec![(x, glyph)]));
        }
        for (_bucket, mut line_chars) in grouped {
            line_chars.sort_by(|left, right| {
                left.0
                    .partial_cmp(&right.0)
                    .unwrap_or(std::cmp::Ordering::Equal)
            });
            let line = join_line(&line_chars);
            if !line.is_empty() {
                lines.push(line);
            }
        }
    }
    Ok(lines)
}

fn origin_y(origin: &(PdfPoints, PdfPoints)) -> f32 {
    origin.1.value
}

fn origin_x(origin: &(PdfPoints, PdfPoints)) -> f32 {
    origin.0.value
}

fn join_line(characters: &[(f32, char)]) -> String {
    // A fixed gap threshold misreads proportional fonts. Use the median
    // character advance on this line as the baseline and only insert a space
    // for clearly wider gaps (word boundaries).
    let mut deltas: Vec<f32> = characters
        .windows(2)
        .map(|pair| pair[1].0 - pair[0].0)
        .filter(|delta| delta.is_finite() && *delta > 0.0)
        .collect();
    deltas.sort_by(|left, right| left.partial_cmp(right).unwrap_or(std::cmp::Ordering::Equal));
    let median = deltas.get(deltas.len() / 2).copied().unwrap_or(0.0);
    let mut line = String::new();
    for (index, (x, glyph)) in characters.iter().enumerate() {
        if index > 0 {
            let delta = x - characters[index - 1].0;
            if median > 0.0 && delta > median * 2.5 && !line.ends_with(' ') {
                line.push(' ');
            }
        }
        line.push(*glyph);
    }
    line.trim().to_owned()
}

#[cfg(test)]
mod tests {
    // Extractor behaviour is verified by scripts/parser_parity.py against the
    // preserved synthetic PDF; no fabricated PDF bytes are needed here.
}

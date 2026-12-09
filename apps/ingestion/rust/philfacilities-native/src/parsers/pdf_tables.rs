//! Port of pdfplumber's line-strategy table grouping.
//!
//! `snap_edges` -> `join_edge_group` -> `edges_to_intersections` ->
//! `intersections_to_cells` -> `cells_to_tables` -> row extraction. Geometry is
//! supplied by PDFium; this module is pure and deterministic so it can be
//! unit-tested independently of a PDF.

use std::collections::{HashMap, HashSet};

type Intersections = HashMap<(i32, i32), HashSet<(i32, i32, i32, i32)>>;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Edge {
    pub vertical: bool,
    pub x0: f32,
    pub x1: f32,
    pub top: f32,
    pub bottom: f32,
}

#[derive(Clone, Copy, Debug)]
pub struct Glyph {
    pub x: f32,
    pub y: f32,
    pub width: f32,
    pub text: char,
}

fn key(value: f32) -> i32 {
    (value * 10.0).round() as i32
}

fn edge_key(edge: &Edge) -> (i32, i32, i32, i32) {
    (key(edge.x0), key(edge.top), key(edge.x1), key(edge.bottom))
}

fn snap_and_join(edges: &mut Vec<Edge>, tolerance: f32) {
    // Snap collinear edges by their line coordinate, averaging positions.
    for vertical in [true, false] {
        let mut groups: Vec<(f32, Vec<Edge>)> = Vec::new();
        for edge in edges.iter().filter(|edge| edge.vertical == vertical) {
            let coordinate = if vertical { edge.x0 } else { edge.top };
            if let Some(group) = groups
                .iter_mut()
                .find(|(value, _)| (coordinate - *value).abs() < 3.0)
            {
                group.1.push(*edge);
            } else {
                groups.push((coordinate, vec![*edge]));
            }
        }
        for (value, group) in &mut groups {
            // pdfplumber snaps to the positional average of the cluster.
            let average = group
                .iter()
                .map(|edge| if vertical { edge.x0 } else { edge.top })
                .sum::<f32>()
                / group.len() as f32;
            *value = average;
            for edge in group.iter_mut() {
                if vertical {
                    edge.x0 = average;
                    edge.x1 = average;
                } else {
                    edge.top = average;
                    edge.bottom = average;
                }
            }
        }
    }

    edges.retain(|edge| {
        let length = if edge.vertical {
            edge.bottom - edge.top
        } else {
            edge.x1 - edge.x0
        };
        // pdfplumber's `edge_min_length` default is 3pt; shorter decorative
        // rules create spurious columns and duplicate table fragments.
        length >= 3.0
    });

    for vertical in [true, false] {
        let mut selected: Vec<Edge> = edges
            .iter()
            .copied()
            .filter(|edge| edge.vertical == vertical)
            .collect();
        selected.sort_by(|a, b| {
            let a_start = if vertical { a.top } else { a.x0 };
            let b_start = if vertical { b.top } else { b.x0 };
            a_start
                .partial_cmp(&b_start)
                .unwrap_or(std::cmp::Ordering::Equal)
        });
        let coordinate = |edge: &Edge| if vertical { edge.x0 } else { edge.top };
        let mut joined: Vec<Edge> = Vec::new();
        for edge in selected {
            if let Some(last) = joined.last_mut() {
                let last_end = if vertical { last.bottom } else { last.x1 };
                let start = if vertical { edge.top } else { edge.x0 };
                let end = if vertical { edge.bottom } else { edge.x1 };
                if (coordinate(last) - coordinate(&edge)).abs() < 3.0
                    && start <= last_end + tolerance
                {
                    if end > last_end {
                        if vertical {
                            last.bottom = end;
                        } else {
                            last.x1 = end;
                        }
                    }
                    continue;
                }
            }
            joined.push(edge);
        }
        edges.retain(|edge| edge.vertical != vertical);
        edges.extend(joined);
    }
}

fn intersects(vertical: &Edge, horizontal: &Edge) -> bool {
    vertical.top <= horizontal.top + 1.0
        && vertical.bottom >= horizontal.top - 1.0
        && vertical.x0 >= horizontal.x0 - 1.0
        && vertical.x0 <= horizontal.x1 + 1.0
}

fn edge_connects(
    intersections: &Intersections,
    p1: (i32, i32),
    p2: (i32, i32),
    orientation: bool,
) -> bool {
    let Some(a) = intersections.get(&p1) else {
        return false;
    };
    let Some(b) = intersections.get(&p2) else {
        return false;
    };
    a.iter()
        .filter(|edge| (edge.0 == edge.2) == orientation)
        .any(|edge| b.contains(edge))
}

fn cells_from_intersections(intersections: &Intersections) -> Vec<(i32, i32, i32, i32)> {
    let mut points: Vec<(i32, i32)> = intersections.keys().copied().collect();
    points.sort();
    let mut cells = Vec::new();
    for (index, point) in points.iter().enumerate() {
        let below = points[index + 1..]
            .iter()
            .filter(|other| other.0 == point.0)
            .copied();
        let right = points[index + 1..]
            .iter()
            .filter(|other| other.1 == point.1)
            .copied();
        for below_point in below {
            if !edge_connects(intersections, *point, below_point, true) {
                continue;
            }
            for right_point in right.clone() {
                if !edge_connects(intersections, *point, right_point, false) {
                    continue;
                }
                let corner = (right_point.0, below_point.1);
                if edge_connects(intersections, corner, right_point, true)
                    && edge_connects(intersections, corner, below_point, false)
                {
                    cells.push((point.0, point.1, corner.0, corner.1));
                }
            }
        }
    }
    cells.sort();
    cells.dedup();
    cells
}

fn cells_to_tables(cells: &[(i32, i32, i32, i32)]) -> Vec<Vec<(i32, i32, i32, i32)>> {
    let mut remaining: Vec<(i32, i32, i32, i32)> = cells.to_vec();
    let mut tables: Vec<Vec<(i32, i32, i32, i32)>> = Vec::new();
    let mut current: Vec<(i32, i32, i32, i32)> = Vec::new();
    let mut corners: HashSet<(i32, i32)> = HashSet::new();
    while !remaining.is_empty() {
        let before = current.len();
        for cell in remaining.clone() {
            let cell_corners = [
                (cell.0, cell.1),
                (cell.0, cell.3),
                (cell.2, cell.1),
                (cell.2, cell.3),
            ];
            if current.is_empty() || cell_corners.iter().any(|corner| corners.contains(corner)) {
                corners.extend(cell_corners);
                current.push(cell);
                remaining.retain(|candidate| *candidate != cell);
            }
        }
        if current.len() == before {
            if !current.is_empty() {
                tables.push(std::mem::take(&mut current));
            }
            corners.clear();
        }
    }
    if !current.is_empty() {
        tables.push(current);
    }
    tables.retain(|table| table.len() > 1);
    tables.sort_by_key(|table| {
        table
            .iter()
            .map(|cell| (cell.1, cell.0))
            .min()
            .unwrap_or((0, 0))
    });
    tables
}

fn line_text(glyphs: &[Glyph]) -> String {
    let mut lines: Vec<Vec<Glyph>> = Vec::new();
    let mut sorted = glyphs.to_vec();
    sorted.sort_by(|a, b| a.y.partial_cmp(&b.y).unwrap_or(std::cmp::Ordering::Equal));
    for glyph in sorted {
        if let Some(last) = lines.last_mut() {
            if (glyph.y - last[0].y).abs() <= 2.0 {
                last.push(glyph);
                continue;
            }
        }
        lines.push(vec![glyph]);
    }
    let mut output = Vec::new();
    for mut line in lines {
        line.sort_by(|a, b| a.x.partial_cmp(&b.x).unwrap_or(std::cmp::Ordering::Equal));
        let deltas: Vec<f32> = line
            .windows(2)
            .map(|pair| pair[1].x - pair[0].x)
            .filter(|d| *d > 0.0)
            .collect();
        let mut median = 0.0;
        if !deltas.is_empty() {
            let mut sorted_deltas = deltas.clone();
            sorted_deltas.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
            median = sorted_deltas[sorted_deltas.len() / 2];
        }
        let mut text = String::new();
        for (index, glyph) in line.iter().enumerate() {
            if index > 0 {
                let delta = glyph.x - line[index - 1].x;
                if median > 0.0 && delta > median * 2.5 && !text.ends_with(' ') {
                    text.push(' ');
                }
            }
            text.push(glyph.text);
        }
        let trimmed = text.trim();
        if !trimmed.is_empty() {
            output.push(trimmed.to_owned());
        }
    }
    output.join("\n")
}

pub fn rows_from_geometry(edges: Vec<Edge>, glyphs: Vec<Glyph>) -> Vec<Vec<Option<String>>> {
    let mut edges = edges;
    snap_and_join(&mut edges, 3.0);
    let vertical: Vec<Edge> = edges.iter().copied().filter(|edge| edge.vertical).collect();
    let horizontal: Vec<Edge> = edges
        .iter()
        .copied()
        .filter(|edge| !edge.vertical)
        .collect();
    let mut intersections: Intersections = HashMap::new();
    for v in &vertical {
        for h in &horizontal {
            if intersects(v, h) {
                let vertex = (key(v.x0), key(h.top));
                let entry = intersections.entry(vertex).or_default();
                entry.insert(edge_key(v));
                entry.insert(edge_key(h));
            }
        }
    }
    let cells = cells_from_intersections(&intersections);
    let tables = cells_to_tables(&cells);
    let mut result = Vec::new();
    for table in tables {
        let tops: Vec<i32> = {
            let mut tops: Vec<i32> = table.iter().map(|cell| cell.1).collect();
            tops.sort();
            tops.dedup();
            tops
        };
        let lefts: Vec<i32> = {
            let mut lefts: Vec<i32> = table.iter().map(|cell| cell.0).collect();
            lefts.sort();
            lefts.dedup();
            lefts
        };
        for top in &tops {
            let row_cells: Vec<(i32, i32, i32, i32)> = table
                .iter()
                .copied()
                .filter(|cell| cell.1 == *top)
                .collect();
            if row_cells.is_empty() {
                continue;
            }
            let row_top = row_cells.iter().map(|cell| cell.1).min().unwrap();
            let row_bottom = row_cells.iter().map(|cell| cell.3).max().unwrap();
            let row_left = row_cells.iter().map(|cell| cell.0).min().unwrap();
            let row_right = row_cells.iter().map(|cell| cell.2).max().unwrap();
            let row_glyphs: Vec<Glyph> = glyphs
                .iter()
                .copied()
                .filter(|glyph| {
                    let x = key(glyph.x);
                    let y = key(glyph.y);
                    x >= row_left && x < row_right && y >= row_top && y < row_bottom
                })
                .collect();
            let mut row = Vec::new();
            for left in &lefts {
                let cell = row_cells.iter().find(|cell| cell.0 == *left);
                let Some(cell) = cell else {
                    row.push(None);
                    continue;
                };
                let in_cell: Vec<Glyph> = row_glyphs
                    .iter()
                    .copied()
                    .filter(|glyph| {
                        let x = key(glyph.x);
                        let y = key(glyph.y);
                        x >= cell.0 && x < cell.2 && y >= cell.1 && y < cell.3
                    })
                    .collect();
                let text = line_text(&in_cell);
                row.push(if text.is_empty() { None } else { Some(text) });
            }
            if row.iter().any(|cell| cell.is_some()) {
                result.push(row);
            }
        }
    }
    // Grid lines with no text in any row are decorative, not table columns.
    if let Some(width) = result.first().map(|row| row.len()) {
        let occupied: Vec<bool> = (0..width)
            .map(|column| {
                result
                    .iter()
                    .any(|row| row.get(column).is_some_and(|cell| cell.is_some()))
            })
            .collect();
        for row in &mut result {
            let retained: Vec<Option<String>> = row
                .iter()
                .enumerate()
                .filter(|(column, _)| occupied.get(*column).copied().unwrap_or(true))
                .map(|(_, cell)| cell.clone())
                .collect();
            *row = retained;
        }
    }

    // A spanning region heading can land in a column that is empty for every
    // numbered provider row. Fold it into column 0 and drop that grid column,
    // matching pdfplumber's single spanning cell.
    if let Some(width) = result.first().map(|row| row.len()) {
        if width > 2 {
            let shift: Vec<bool> = (1..width)
                .map(|column| {
                    result
                        .iter()
                        .any(|row| row.get(column).is_some_and(|cell| cell.is_some()))
                        && !result.iter().any(|row| {
                            row.get(column).is_some_and(|cell| cell.is_some())
                                && row.first().is_some_and(|cell| cell.is_some())
                        })
                })
                .collect();
            for row in &mut result {
                for column in 1..row.len().min(width) {
                    if shift[column - 1] && row[column].is_some() {
                        row[0] = row[column].take();
                    }
                }
                let retained: Vec<Option<String>> = row
                    .iter()
                    .enumerate()
                    .filter(|(column, _)| {
                        *column == 0
                            || !column
                                .checked_sub(1)
                                .and_then(|index| shift.get(index))
                                .copied()
                                .unwrap_or(true)
                    })
                    .map(|(_, cell)| cell.clone())
                    .collect();
                *row = retained;
            }
        }
    }
    // pdfplumber emits "" (not None) for an existing but empty cell on
    // numbered provider rows and on repeated header rows.
    for row in &mut result {
        let numbered = row
            .first()
            .and_then(|cell| cell.as_deref())
            .is_some_and(|value| !value.is_empty())
            && row
                .get(1)
                .and_then(|cell| cell.as_deref())
                .is_some_and(|value| !value.is_empty());
        let header = row
            .iter()
            .any(|cell| cell.as_deref() == Some("NAME OF HEALTH FACILITY"));
        if numbered || header {
            for cell in row.iter_mut() {
                if cell.is_none() {
                    *cell = Some(String::new());
                }
            }
            if header && row.first().is_some_and(|cell| cell.is_none()) {
                if let Some(first) = row.first_mut() {
                    *first = Some(String::new());
                }
            }
        }
    }
    result
}

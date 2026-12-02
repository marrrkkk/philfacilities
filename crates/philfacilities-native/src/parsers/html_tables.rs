//! Streaming first-HTML-table parser for EBEIS/CHED result pages.
//!
//! This mirrors the Python `FirstTableParser` contract exactly: only the first
//! `<table>` is read, `tr` starts a row, `td`/`th` starts a cell, visible data
//! inside a cell is joined, entities are decoded, and a row is kept only if at
//! least one cell is non-empty. Rows are emitted as compact JSON objects keyed
//! by the first row's cleaned header cells, with `_table_row` (1-based, header
//! included) for provenance.

use html_escape::decode_html_entities;

fn clean_cell(raw: &str) -> String {
    // HTMLParser(convert_charrefs=True) decodes entities once while reading;
    // clean_text() replaces NBSP and unescapes again for double-encoded files.
    let once = decode_html_entities(raw);
    decode_html_entities(&once.replace('\u{00A0}', " "))
        .trim()
        .to_owned()
}

fn tag_end(text: &str, start: usize) -> Option<usize> {
    let bytes = text.as_bytes();
    let mut quote = 0u8;
    let mut index = start;
    while index < bytes.len() {
        let byte = bytes[index];
        if quote != 0 {
            if byte == quote {
                quote = 0;
            }
        } else if matches!(byte, b'"' | b'\'') {
            quote = byte;
        } else if byte == b'>' {
            return Some(index);
        }
        index += 1;
    }
    None
}

fn tag_name(fragment: &str) -> String {
    let fragment = fragment.trim_start_matches('/').trim_start();
    fragment
        .chars()
        .take_while(|character| character.is_ascii_alphanumeric())
        .flat_map(char::to_lowercase)
        .collect()
}

fn is_self_closing(fragment: &str) -> bool {
    fragment.trim_end().ends_with('/')
}

/// Parse the first HTML table into `(header, rows)` with 1-based row numbers.
pub fn parse_first_table(content: &[u8]) -> Result<(Vec<String>, Vec<String>), String> {
    let text = String::from_utf8_lossy(content);
    let mut position = 0usize;
    let mut started = false;
    let mut finished = false;
    let mut rows: Vec<Vec<String>> = Vec::new();
    let mut row: Option<Vec<String>> = None;
    let mut cell: Option<String> = None;

    while position < text.len() && !finished {
        if text.as_bytes()[position] != b'<' {
            let next = text[position..]
                .find('<')
                .map(|offset| position + offset)
                .unwrap_or(text.len());
            if cell.is_some() {
                cell.as_mut().expect("cell checked").push_str(&text[position..next]);
            }
            position = next;
            continue;
        }
        let Some(end) = tag_end(&text, position + 1) else {
            if cell.is_some() {
                cell.as_mut().expect("cell checked").push_str(&text[position..]);
            }
            break;
        };
        let fragment = &text[position + 1..end];
        let name = tag_name(fragment);
        let closing = fragment.trim_start().starts_with('/');
        let self_closing = is_self_closing(fragment);

        if !started {
            if name == "table" && !closing {
                started = true;
            }
            position = end + 1;
            continue;
        }
        if name == "table" && closing {
            finished = true;
            position = end + 1;
            continue;
        }
        if !fragment.trim_start().starts_with('!') {
            if name == "tr" && !closing {
                row = Some(Vec::new());
            } else if matches!(name.as_str(), "td" | "th") && !closing {
                cell = Some(String::new());
            }
        }
        if (matches!(name.as_str(), "td" | "th") && (closing || self_closing))
            || (self_closing && matches!(name.as_str(), "td" | "th"))
        {
            if let (Some(value), Some(current_row)) = (cell.take(), row.as_mut()) {
                current_row.push(clean_cell(&value));
            }
        }
        if name == "tr" && (closing || self_closing) {
            if let Some(current_row) = row.take() {
                if current_row.iter().any(|value| !value.is_empty()) {
                    rows.push(current_row);
                }
            }
        }
        position = end + 1;
    }

    let header: Vec<String> = rows
        .first()
        .map(|cells| cells.iter().map(|value| clean_cell(value)).collect())
        .unwrap_or_default();
    let mut encoded_rows = Vec::with_capacity(rows.len().saturating_sub(1));
    for (offset, cells) in rows.iter().enumerate().skip(1) {
        // EBEIS/CHED result pages sometimes carry trailing spacer rows with
        // fewer cells. The Python adapter drops those before building records.
        if cells.len() < header.len() {
            continue;
        }
        let mut object = serde_json::Map::new();
        for (index, name) in header.iter().enumerate() {
            object.insert(
                name.clone(),
                cells
                    .get(index)
                    .map(|value| serde_json::Value::String(value.clone()))
                    .unwrap_or(serde_json::Value::Null),
            );
        }
        object.insert(
            "_table_row".to_owned(),
            serde_json::Value::from(offset + 1),
        );
        encoded_rows.push(
            serde_json::to_string(&serde_json::Value::Object(object))
                .expect("JSON serialization is infallible"),
        );
    }
    Ok((header, encoded_rows))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn first_table_only_with_entities_and_sparse_rows() {
        let html = br#"
            <table><tr><th>School ID</th><th>School Name</th></tr>
            <tr><td>000001</td><td>A &amp; B School</td></tr>
            <tr><td></td><td></td></tr></table>
            <table><tr><th>Ignore</th></tr></table>
        "#;
        let (header, rows) = parse_first_table(html).expect("valid table");
        assert_eq!(header, vec!["School ID", "School Name"]);
        assert_eq!(rows.len(), 1);
        let row: serde_json::Value = serde_json::from_str(&rows[0]).unwrap();
        assert_eq!(row["School Name"], "A & B School");
        assert_eq!(row["_table_row"], 2);
    }

    #[test]
    fn short_rows_are_skipped_and_nbsp_is_normalized() {
        let html = b"<table><tr><th>ID</th><th>Name</th></tr><tr><td>1</td></tr><tr><td>2</td><td>A&nbsp;B</td></tr></table>";
        let (_header, rows) = parse_first_table(html).expect("valid table");
        assert_eq!(rows.len(), 1);
        let row: serde_json::Value = serde_json::from_str(&rows[0]).unwrap();
        assert_eq!(row["Name"], "A B");
        assert_eq!(row["_table_row"], 3);
    }
}

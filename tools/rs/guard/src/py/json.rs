//! Twin of Python's JSON writer in the guard's three forms: `json.dumps(x)`,
//! `json.dumps(x, sort_keys=True)` and `json.dump(x, fh, indent=2, sort_keys=True)`, with
//! `ensure_ascii`. Integers are `i64`, keys are text; no float (the guard writes none).

use serde_json::Value as J;

/// A value the guard writes; a dictionary is its pairs in insertion order.
#[derive(Debug, PartialEq)]
pub enum Value {
    Null,
    Bool(bool),
    Int(i64),
    Str(String),
    List(Vec<Value>),
    Dict(Vec<(String, Value)>),
}

#[derive(Clone, Copy, PartialEq)]
pub enum Form {
    Dumps,
    Sorted,
    Indent2Sorted,
}

impl From<&J> for Value {
    /// A vector's value: `{"d": [[key, value], ...]}` is a dictionary in that order (the file's
    /// keys are sorted); any other object, an answer's, is taken in serde_json's order.
    fn from(j: &J) -> Self {
        match j {
            J::Null => Value::Null,
            J::Bool(b) => Value::Bool(*b),
            J::Number(n) => Value::Int(n.as_i64().expect("an i64")),
            J::String(s) => Value::Str(s.clone()),
            J::Array(a) => Value::List(a.iter().map(Value::from).collect()),
            J::Object(o) => match (o.len(), o.get("d").and_then(J::as_array)) {
                (1, Some(pairs)) => Value::Dict(
                    pairs
                        .iter()
                        .map(|p| (p[0].as_str().unwrap().to_string(), Value::from(&p[1])))
                        .collect(),
                ),
                _ => Value::Dict(o.iter().map(|(k, v)| (k.clone(), Value::from(v))).collect()),
            },
        }
    }
}

pub fn dumps(v: &Value, form: Form) -> String {
    let mut out = String::new();
    write(v, form, 0, &mut out);
    out
}

/// Before an item: Python's item separator (", ", or "," and a new line under indent=2).
fn item(form: Form, first: bool, depth: usize, out: &mut String) {
    let indent = form == Form::Indent2Sorted;
    if !first {
        out.push_str(if indent { "," } else { ", " });
    }
    if indent {
        out.push('\n');
        out.push_str(&"  ".repeat(depth));
    }
}

fn close(form: Form, depth: usize, end: char, out: &mut String) {
    if form == Form::Indent2Sorted {
        out.push('\n');
        out.push_str(&"  ".repeat(depth));
    }
    out.push(end);
}

fn write(v: &Value, form: Form, depth: usize, out: &mut String) {
    match v {
        Value::Null => out.push_str("null"),
        Value::Bool(b) => out.push_str(if *b { "true" } else { "false" }),
        Value::Int(i) => out.push_str(&i.to_string()),
        Value::Str(s) => string(s, out),
        Value::List(items) if items.is_empty() => out.push_str("[]"),
        Value::Dict(pairs) if pairs.is_empty() => out.push_str("{}"),
        Value::List(items) => {
            out.push('[');
            for (i, x) in items.iter().enumerate() {
                item(form, i == 0, depth + 1, out);
                write(x, form, depth + 1, out);
            }
            close(form, depth, ']', out);
        }
        Value::Dict(pairs) => {
            let mut pairs: Vec<&(String, Value)> = pairs.iter().collect();
            if form != Form::Dumps {
                pairs.sort_by(|a, b| a.0.cmp(&b.0)); // UTF-8 order is code point order
            }
            out.push('{');
            for (i, (k, x)) in pairs.into_iter().enumerate() {
                item(form, i == 0, depth + 1, out);
                string(k, out);
                out.push_str(": ");
                write(x, form, depth + 1, out);
            }
            close(form, depth, '}', out);
        }
    }
}

/// `ensure_ascii`: the short escapes, printable ASCII as it is, every other code point as
/// `\uxxxx` in lower-case hex, a surrogate pair above U+FFFF.
fn string(s: &str, out: &mut String) {
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{8}' => out.push_str("\\b"),
            '\u{c}' => out.push_str("\\f"),
            ' '..='~' => out.push(c),
            _ => {
                let mut units = [0u16; 2];
                for u in c.encode_utf16(&mut units) {
                    out.push_str(&format!("\\u{u:04x}"));
                }
            }
        }
    }
    out.push('"');
}

/// The vectors' `fn` for each form; None: not a JSON function.
pub(super) fn answer(f: &str, args: &[J]) -> Option<J> {
    let form = match f {
        "json.dumps" => Form::Dumps,
        "json.dumps_sorted" => Form::Sorted,
        "json.dump_indent2_sorted" => Form::Indent2Sorted,
        _ => return None,
    };
    match args {
        [v] => Some(J::from(dumps(&Value::from(v), form))),
        _ => None,
    }
}

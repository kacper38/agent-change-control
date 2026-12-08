//! Twin of the guard's `str` methods in the forms it calls: `split()`, `split(sep)`,
//! `split(sep, n)`, `rsplit(sep, n)`, `strip()`, `strip(chars)`, `lstrip()`, `lstrip(chars)`,
//! `rstrip(chars)` and `splitlines()`. White space is `str.isspace`'s (U+001C to U+001F as
//! well, which Rust's is not); line breaks are `splitlines`'s, not `lines()`'s. Python's
//! `ValueError` of an empty separator is an error value.

use serde_json::{Value as J, json};

/// Python's `ValueError: empty separator` of `split` and `rsplit`.
#[derive(Debug, PartialEq)]
pub struct ValueError;

pub fn is_space(c: char) -> bool {
    c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c)
}

pub fn is_line_break(c: char) -> bool {
    matches!(
        c,
        '\n' | '\r' | '\u{b}' | '\u{c}' | '\u{1c}'..='\u{1e}' | '\u{85}' | '\u{2028}' | '\u{2029}'
    )
}

/// `s.split()`: the runs of text between runs of white space.
pub fn split_space(s: &str) -> Vec<&str> {
    s.split(is_space).filter(|t| !t.is_empty()).collect()
}

/// `s.split(sep)` and `s.split(sep, n)`.
pub fn split<'a>(s: &'a str, sep: &str, n: Option<usize>) -> Result<Vec<&'a str>, ValueError> {
    if sep.is_empty() {
        return Err(ValueError);
    }
    Ok(match n {
        None => s.split(sep).collect(),
        Some(n) => s.splitn(n + 1, sep).collect(),
    })
}

/// `s.rsplit(sep, n)`: the cuts made from the right.
pub fn rsplit<'a>(s: &'a str, sep: &str, n: usize) -> Result<Vec<&'a str>, ValueError> {
    if sep.is_empty() {
        return Err(ValueError);
    }
    let mut out: Vec<&str> = s.rsplitn(n + 1, sep).collect();
    out.reverse();
    Ok(out)
}

/// `strip`, `lstrip` and `rstrip`: white space when `chars` is None, else each of its characters.
pub fn strip<'a>(s: &'a str, chars: Option<&str>, left: bool, right: bool) -> &'a str {
    let hit = |c: char| chars.map_or(is_space(c), |cs| cs.contains(c));
    let s = if left { s.trim_start_matches(hit) } else { s };
    if right { s.trim_end_matches(hit) } else { s }
}

/// `s.splitlines()`: `\r\n` is one break, and no empty last line after a final break.
pub fn splitlines(s: &str) -> Vec<&str> {
    let (mut out, mut start) = (Vec::new(), 0);
    let mut it = s.char_indices().peekable();
    while let Some((i, c)) = it.next() {
        if is_line_break(c) {
            out.push(&s[start..i]);
            start = i + c.len_utf8();
            if c == '\r' && it.next_if(|&(_, n)| n == '\n').is_some() {
                start += 1;
            }
        }
    }
    if start < s.len() {
        out.push(&s[start..]);
    }
    out
}

/// The vectors' `fn` and arguments; None: not a text function, or a form it does not take.
pub(super) fn answer(f: &str, args: &[J]) -> Option<J> {
    let s = |i: usize| args.get(i).and_then(J::as_str);
    let n = |i: usize| args.get(i).and_then(J::as_u64).map(|n| n as usize);
    let err = |r: Result<Vec<&str>, ValueError>| r.map_or(json!({"raises": "ValueError"}), J::from);
    Some(match (f, args.len()) {
        ("str.split", 1) => J::from(split_space(s(0)?)),
        ("str.split", 2) => err(split(s(0)?, s(1)?, None)),
        ("str.split", 3) => err(split(s(0)?, s(1)?, Some(n(2)?))),
        ("str.rsplit", 3) => err(rsplit(s(0)?, s(1)?, n(2)?)),
        ("str.strip", 1 | 2) => J::from(strip(s(0)?, s(1), true, true)),
        ("str.lstrip", 1 | 2) => J::from(strip(s(0)?, s(1), true, false)),
        ("str.rstrip", 2) => J::from(strip(s(0)?, s(1), false, true)),
        ("str.splitlines", 1) => J::from(splitlines(s(0)?)),
        _ => return None,
    })
}

/// The predicate a set vector names: white space for `str.split`, line breaks for `splitlines`.
pub(super) fn set(f: &str) -> Option<fn(char) -> bool> {
    match f {
        "str.split" => Some(is_space),
        "str.splitlines" => Some(is_line_break),
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Python's `"a".split("")` and `"a".rsplit("", 1)` raise `ValueError: empty separator`.
    #[test]
    fn an_empty_separator_is_pythons_value_error() {
        let raises = Some(json!({"raises": "ValueError"}));
        for args in [json!(["a", ""]), json!(["a", "", 1])] {
            assert_eq!(answer("str.split", args.as_array().unwrap()), raises);
        }
        assert_eq!(
            answer("str.rsplit", json!(["a", "", 1]).as_array().unwrap()),
            raises
        );
    }
}

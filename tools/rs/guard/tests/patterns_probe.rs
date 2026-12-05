//! Probe (e) of the Phase 3 plan (tracker item #140): what the `regex` crate makes of each
//! pattern of the Python guard as written, read from the dump
//! tools/guard/tests/conformance/patterns/patterns.jsonl (pattern_dump.py writes it). One
//! rewrite only: `\Z` becomes `\z`. Nothing is translated here; that is run 4's work.
//!
//! Every hand pattern (way A, B or C) must be refused with a syntax error and every `direct` one
//! must compile, the records of REFUSED excepted, exactly. It writes probe-e.jsonl into the
//! TMPDIR build.sh sets (tools/rs/target/tmp): the bounded gap of `_HI_COARSE[0]` first, then
//! one line per record. The times are the debug profile's: no decision rests on them.

use std::io::Write;
use std::time::Instant;

use regex::{Error, Regex, RegexBuilder};
use serde_json::{Value, json};

/// The crate's default size limit (regex 1.13.2, builders.rs: `10 * (1 << 20)`).
const DEFAULT_LIMIT: usize = 10 << 20;
/// The step of the bisection of the smallest size limit.
const STEP: usize = 64 << 10;
/// Plan section 9: the bounded gap, the first thing probe (e) asks about.
const GAP: &str = r"[^|;&\n]{0,2000}";
/// `direct` records the crate refuses as written: (id, the error's line). Each is a translation
/// rule beyond the plan's four, for run 4.
const REFUSED: &[(&str, &str)] = &[];
const DUMP: &str = "/../../guard/tests/conformance/patterns/patterns.jsonl";

fn dump() -> (Value, Vec<Value>) {
    let path = format!("{}{DUMP}", env!("CARGO_MANIFEST_DIR"));
    let text = std::fs::read_to_string(&path)
        .unwrap_or_else(|e| panic!("the dump {path} cannot be read: {e}"));
    let mut lines = text
        .lines()
        .map(|l| serde_json::from_str(l).expect("a JSON line"));
    let header = lines.next().expect("a first line");
    (header, lines.collect())
}

/// Python's `\Z` is the crate's `\z`; every other escape stays as written.
fn rewrite(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut chars = text.chars();
    while let Some(c) = chars.next() {
        out.push(c);
        if c == '\\' {
            match chars.next() {
                Some('Z') => out.push('z'),
                Some(next) => out.push(next),
                None => {}
            }
        }
    }
    out
}

fn compile(text: &str, flags: &[Value], limit: usize) -> Result<Regex, Error> {
    let mut b = RegexBuilder::new(&rewrite(text));
    b.size_limit(limit);
    for flag in flags {
        match flag.as_str() {
            Some("IGNORECASE") => b.case_insensitive(true),
            Some("MULTILINE") => b.multi_line(true),
            Some("DOTALL") => b.dot_matches_new_line(true),
            other => panic!("a flag the probe does not carry: {other:?}"),
        };
    }
    b.build()
}

/// The line of the crate's message that says what is wrong (`error: …`), else its first line:
/// the first line of a syntax error is always `regex parse error:`.
fn reason(e: &Error) -> String {
    let text = e.to_string();
    let first = text.lines().next().unwrap_or("").to_string();
    let line = text.lines().find(|l| l.starts_with("error:"));
    line.map_or(first, str::to_string)
}

/// The smallest size limit, a multiple of STEP, that compiles the pattern; None above 1 GiB.
fn smallest_limit(text: &str, flags: &[Value]) -> Option<usize> {
    let (mut lo, mut hi) = (0, STEP); // lo fails (or is 0), hi is tried
    while compile(text, flags, hi).is_err() {
        if hi >= 1 << 30 {
            return None;
        }
        (lo, hi) = (hi, hi * 2);
    }
    while hi - lo > STEP {
        let mid = (lo + hi) / 2 / STEP * STEP;
        if compile(text, flags, mid).is_ok() {
            hi = mid;
        } else {
            lo = mid;
        }
    }
    Some(hi)
}

fn timed(text: &str, flags: &[Value]) -> (Result<Regex, Error>, u128) {
    let start = Instant::now();
    let r = compile(text, flags, DEFAULT_LIMIT);
    (r, start.elapsed().as_micros())
}

/// None when the record compiles as `way` and REFUSED say it should, else what is wrong.
fn verdict(id: &str, way: Option<&str>, got: &Result<Regex, Error>) -> Option<String> {
    let listed = REFUSED
        .iter()
        .find(|(rid, _)| *rid == id)
        .map(|(_, msg)| *msg);
    match (way, got, listed) {
        (Some("direct"), Ok(_), None) => None,
        (Some("direct"), Err(e), Some(msg)) if reason(e) == msg => None,
        (Some("direct"), Err(e), _) => Some(format!("{id}: refused, unlisted: {}", reason(e))),
        (Some("direct"), Ok(_), Some(_)) => Some(format!("{id}: listed in REFUSED, compiles")),
        (_, Err(Error::Syntax(_)), None) => None,
        (way, _, _) => Some(format!(
            "{id}: way {way:?}, not refused with a syntax error"
        )),
    }
}

#[test]
fn probe_e_what_the_regex_crate_makes_of_each_pattern_as_written() {
    let (header, records) = dump();
    let count = header["count"].as_u64();
    assert_eq!(
        Some(records.len() as u64),
        count,
        "records against the first line"
    );
    let mut out = Vec::new();

    let coarse = records.iter().find(|r| r["id"] == "_HI_COARSE[0]");
    let text = coarse.expect("the record _HI_COARSE[0]")["text"]
        .as_str()
        .unwrap();
    assert_eq!(
        text.matches(r"(?!\|)").count(),
        1,
        "_HI_COARSE[0] holds (?!\\|) once"
    );
    let candidate = text.replacen(r"(?!\|)", "", 1);
    assert!(
        candidate.contains(GAP),
        "the candidate holds the bounded gap"
    );
    let probes = [
        (
            "bounded gap: _HI_COARSE[0] without (?!\\|), way B's candidate",
            &candidate[..],
        ),
        ("bounded gap alone", GAP),
    ];
    for (probe, pattern) in probes {
        let (r, micros) = timed(pattern, &[]);
        let smallest = smallest_limit(pattern, &[]);
        // the crate's own default, not this file's constant: no size_limit is set on the builder
        let own = RegexBuilder::new(pattern).build();
        assert!(own.is_ok(), "{probe}: refused at the crate's default limit");
        assert!(
            smallest.is_some_and(|s| s <= DEFAULT_LIMIT / 2),
            "{probe}: smallest size limit {smallest:?}, over half of {DEFAULT_LIMIT}"
        );
        out.push(
            json!({"probe": probe, "text": pattern, "compiles_at_default_limit": r.is_ok(),
            "error": r.err().map(|e| reason(&e)), "micros": micros,
            "smallest_size_limit": smallest}),
        );
    }

    let mut problems = Vec::new();
    for r in &records {
        let (id, text) = (r["id"].as_str().unwrap(), r["text"].as_str().unwrap());
        let flags = r["flags"].as_array().unwrap();
        let (got, micros) = timed(text, flags);
        let mut line = json!({"id": id, "way": r["way"], "compiled": got.is_ok(),
            "micros": micros, "error": got.as_ref().err().map(reason)});
        if got.is_ok() && compile(text, flags, 1 << 20).is_err() {
            line["smallest_size_limit"] = json!(smallest_limit(text, flags));
        }
        problems.extend(verdict(id, r["way"].as_str(), &got));
        out.push(line);
    }

    let path = std::env::temp_dir().join("probe-e.jsonl");
    let mut file = std::fs::File::create(&path).expect("probe-e.jsonl can be written");
    for line in &out {
        writeln!(file, "{line}").expect("a line written");
    }
    assert!(problems.is_empty(), "{}", problems.join("\n"));
}

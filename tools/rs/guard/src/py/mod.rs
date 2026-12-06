//! Twins of what the guard uses from Python (tracker item #140, Phase 3 plan step 3.3), each proven by
//! the vectors tools/guard/tests/conformance/twins/vectors.jsonl, which twin_vectors.py writes from
//! Python's own functions. No expected value is typed here: a row's answer, a sweep's digest, a set's
//! code points all come from the file. A file that cannot be read, an `fn` no twin answers, or a count
//! of vectors run that is not the first line's fails; nothing skips.

mod json;
mod path;
mod shlex;
mod text;

use serde_json::Value as J;
use sha2::{Digest, Sha256};

const VECTORS: &str = "/../../guard/tests/conformance/twins/vectors.jsonl";

/// A twin's answer for a vector's `fn` and arguments, as the vectors write it; None: no twin answers.
fn answer(f: &str, args: &[J]) -> Option<J> {
    json::answer(f, args)
        .or_else(|| text::answer(f, args))
        .or_else(|| path::answer(f, args))
        .or_else(|| shlex::answer(f, args))
}

/// A set: the twin's predicate holds for exactly the code points Python wrote, every `char` walked.
fn set(f: &str, v: &J) -> Result<(), String> {
    let is = text::set(f).ok_or("no twin answers")?;
    let want = v["codepoints"].as_array().unwrap();
    let got: Vec<J> = (0..=0x10FFFF)
        .filter_map(char::from_u32)
        .filter(|&c| is(c))
        .map(|c| J::from(c as u32))
        .collect();
    if &got != want {
        return Err(format!("code points {got:?}"));
    }
    Ok(())
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

/// Every text over the alphabet from the empty one to `max_len`, shorter first, then in the
/// alphabet's order.
fn texts(alphabet: &[J], max_len: u64) -> Vec<String> {
    let (mut out, mut last) = (vec![String::new()], vec![String::new()]);
    for _ in 0..max_len {
        last = last
            .iter()
            .flat_map(|t| {
                alphabet
                    .iter()
                    .map(move |a| format!("{t}{}", a.as_str().unwrap()))
            })
            .collect();
        out.extend(last.iter().cloned());
    }
    out
}

/// A sweep: every call's answer written by the JSON twin, one line each, against count and digest.
fn sweep(f: &str, v: &J) -> Result<(), String> {
    let (alphabet, max_len) = (v["alphabet"].as_array().unwrap(), v["max_len"].as_u64());
    let all: Vec<J> = texts(alphabet, max_len.unwrap())
        .into_iter()
        .map(J::from)
        .collect();
    let fixed = v["fixed"].as_array().unwrap();
    let calls: Vec<Vec<J>> = match v["texts"].as_u64() {
        Some(1) => all.iter().map(|t| vec![t.clone()]).collect(),
        Some(2) => all
            .iter()
            .flat_map(|a| all.iter().map(move |b| vec![a.clone(), b.clone()]))
            .collect(),
        other => return Err(format!("texts {other:?}")),
    };
    let mut hash = Sha256::new();
    for mut args in calls.iter().cloned() {
        args.extend(fixed.iter().cloned());
        let got = answer(f, &args).ok_or("no twin answers")?;
        hash.update(json::dumps(&json::Value::from(&got), json::Form::Dumps));
        hash.update(b"\n");
    }
    let digest = hex(&hash.finalize());
    if Some(calls.len() as u64) != v["count"].as_u64() || v["sha256"] != digest.as_str() {
        return Err(format!("{} calls, sha256 {digest}", calls.len()));
    }
    Ok(())
}

/// A row: the answer is `out`, else the object of what was raised.
fn row(f: &str, v: &J) -> Result<(), String> {
    let mut want = v.as_object().unwrap().clone();
    want.remove("fn");
    let args = want.remove("args").ok_or("no args")?;
    let want = want.remove("out").unwrap_or(J::Object(want));
    let got = answer(f, args.as_array().unwrap()).ok_or("no twin answers")?;
    if got != want {
        return Err(format!("answers {got}, Python {want}"));
    }
    Ok(())
}

/// The digest of json.dumps of the text that holds every scalar value.
fn scalars(v: &J) -> Result<(), String> {
    let every: String = (0..=0x10FFFF).filter_map(char::from_u32).collect();
    let got = json::dumps(&json::Value::Str(every), json::Form::Dumps);
    let digest = hex(&Sha256::digest(got.as_bytes()));
    if v["sha256"] != digest.as_str() {
        return Err(format!("sha256 {digest}"));
    }
    Ok(())
}

#[test]
fn every_vector_is_answered_as_python_answered() {
    let path = format!("{}{VECTORS}", env!("CARGO_MANIFEST_DIR"));
    let text = std::fs::read_to_string(&path)
        .unwrap_or_else(|e| panic!("the vectors {path} cannot be read: {e}"));
    let mut lines = text
        .lines()
        .map(|l| serde_json::from_str::<J>(l).expect("a JSON line"));
    let header = lines.next().expect("a first line");
    let (mut run, mut problems) = (0u64, Vec::new());
    for (n, v) in lines.enumerate() {
        let f = v["fn"].as_str().expect("an fn");
        let result = if v.get("alphabet").is_some() {
            sweep(f, &v)
        } else if v.get("codepoints").is_some() {
            set(f, &v)
        } else if v.get("scalars").is_some() {
            scalars(&v)
        } else {
            row(f, &v)
        };
        if let Err(e) = result {
            problems.push(format!("line {}: {f}: {e}", n + 2));
        }
        run += 1;
    }
    assert!(problems.is_empty(), "{}", problems.join("\n"));
    assert_eq!(
        Some(run),
        header["count"].as_u64(),
        "vectors run against the first line"
    );
}

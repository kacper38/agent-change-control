//! The guard's Rust port (tracker item #119). For now it answers `version` and `build` and judges nothing:
//! every other call is denied.
//!
//! Built only by `tools/rs/build.sh`, which hands the build facts below to the compiler as environment
//! variables; a build without them fails, so no other build can claim these facts.

#![forbid(unsafe_code)]

use std::ffi::OsString;
use std::io::{self, Write};
use std::process::ExitCode;

// regex and sha2 serve only the tests until the port's next steps use them in the program; this keeps cargo's
// unused_dependencies lint quiet on the release build without a dev-dependency.
#[cfg(not(test))]
use {regex as _, sha2 as _};

// Twins of what the guard uses from Python (item #140): tests only, until the step that calls one drops cfg(test).
#[cfg(test)]
mod py;

/// The Python guard's version (`VERSION` in tools/guard/guard.py); tools/rs/tests/test_vendor.py compares them.
const VERSION: &str = "0.14.0";
/// SHA-256 of Cargo.lock.
const LOCK: &str = env!("GUARD_LOCK_SHA256");
/// The line `rustc --version` gave at build time.
const RUSTC: &str = env!("GUARD_RUSTC");
/// The source digest build.sh computed over the files the build reads.
const SOURCE: &str = env!("GUARD_SOURCE_SHA256");
/// The target triple the program was built for.
const TARGET: &str = env!("GUARD_TARGET");

/// Exit code of a denial: both harnesses read 2 as deny.
const DENY: u8 = 2;
const DENIED: &str = "guard: this program judges nothing yet (tracker item #119): \
                      every call but `version` and `build` is denied\n";

/// What one call prints and returns.
#[derive(Debug, PartialEq)]
struct Answer {
    stdout: String,
    stderr: String,
    code: u8,
}

/// The build facts as one line of JSON, keys in this order: lock, rustc, source, target.
fn build_line() -> String {
    let mut facts = serde_json::Map::new();
    for (key, value) in [
        ("lock", LOCK),
        ("rustc", RUSTC),
        ("source", SOURCE),
        ("target", TARGET),
    ] {
        facts.insert(key.to_string(), serde_json::Value::from(value));
    }
    format!("{}\n", serde_json::Value::Object(facts))
}

fn answer(args: &[OsString]) -> Answer {
    let said = |stdout: String| Answer {
        stdout,
        stderr: String::new(),
        code: 0,
    };
    match args {
        [verb] if verb.as_os_str() == "version" => said(format!("{VERSION}\n")),
        [verb] if verb.as_os_str() == "build" => said(build_line()),
        _ => Answer {
            stdout: String::new(),
            stderr: DENIED.to_string(),
            code: DENY,
        },
    }
}

fn main() -> ExitCode {
    let args: Vec<OsString> = std::env::args_os().skip(1).collect();
    let answer = answer(&args);
    // A denial stays a denial when standard error cannot be written, so that failure changes nothing.
    let _ = io::stderr().write_all(answer.stderr.as_bytes());
    let mut out = io::stdout().lock();
    if out
        .write_all(answer.stdout.as_bytes())
        .and_then(|()| out.flush())
        .is_err()
    {
        let _ = io::stderr().write_all(b"guard: cannot write to standard output\n");
        return ExitCode::from(1);
    }
    ExitCode::from(answer.code)
}

#[cfg(test)]
mod tests {
    use super::*;
    use regex::Regex;
    use sha2::{Digest, Sha256};

    fn call(args: &[&str]) -> Answer {
        answer(&args.iter().map(OsString::from).collect::<Vec<_>>())
    }

    #[test]
    fn version_prints_the_python_guards_version() {
        let got = call(&["version"]);
        assert_eq!((got.stderr.as_str(), got.code), ("", 0));
        assert!(
            Regex::new(r"\A[0-9]+\.[0-9]+\.[0-9]+\n\z")
                .unwrap()
                .is_match(&got.stdout)
        );
        assert_eq!(got.stdout, format!("{VERSION}\n"));
    }

    #[test]
    fn build_prints_one_json_line_with_its_keys_in_order() {
        let got = call(&["build"]);
        assert_eq!((got.stderr.as_str(), got.code), ("", 0));
        let line = got
            .stdout
            .strip_suffix('\n')
            .expect("a line ends in a newline");
        assert!(!line.contains('\n'));
        let keys = Regex::new(r#""([a-z]+)":"#).unwrap();
        let order: Vec<&str> = keys
            .captures_iter(line)
            .map(|c| c.get(1).unwrap().as_str())
            .collect();
        assert_eq!(order, ["lock", "rustc", "source", "target"]);
        let facts: serde_json::Value = serde_json::from_str(line).unwrap();
        assert_eq!(facts["lock"], LOCK);
        assert_eq!(facts["rustc"], RUSTC);
        assert_eq!(facts["source"], SOURCE);
        assert_eq!(facts["target"], TARGET);
        let hex = Regex::new(r"\A[0-9a-f]{64}\z").unwrap();
        assert!(hex.is_match(LOCK) && hex.is_match(SOURCE));
        assert!(RUSTC.starts_with("rustc "));
    }

    #[test]
    fn every_other_call_is_denied_with_one_line_on_stderr() {
        let calls: [&[&str]; 6] = [
            &[],
            &["help"],
            &["Version"],
            &["version", "extra"],
            &["build", "--wrapper"],
            &["hook", "PreToolUse"],
        ];
        for args in calls {
            let got = call(args);
            assert_eq!(
                got,
                Answer {
                    stdout: String::new(),
                    stderr: DENIED.to_string(),
                    code: DENY
                },
                "{args:?}"
            );
            assert_eq!(got.stderr.lines().count(), 1);
        }
    }

    #[cfg(unix)]
    #[test]
    fn an_argument_that_is_not_utf8_is_denied() {
        use std::os::unix::ffi::OsStringExt;
        let got = answer(&[OsString::from_vec(b"versi\xffon".to_vec())]);
        assert_eq!(got.code, DENY);
    }

    #[test]
    fn sha2_gives_the_known_digest_of_abc() {
        let hex: String = Sha256::digest(b"abc")
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect();
        assert_eq!(
            hex,
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
    }
}

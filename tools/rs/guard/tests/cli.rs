//! The built program's three answers, through its real process: standard output, standard error, exit code.

use std::process::{Command, Output};

fn guard(args: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_guard"))
        .args(args)
        .output()
        .expect("the program starts")
}

#[test]
fn version_answers_on_stdout_and_exits_0() {
    let out = guard(&["version"]);
    assert_eq!(out.status.code(), Some(0));
    assert!(out.stderr.is_empty());
    assert_eq!(out.stdout.iter().filter(|&&b| b == b'\n').count(), 1);
}

#[test]
fn build_answers_one_json_line_and_exits_0() {
    let out = guard(&["build"]);
    assert_eq!(out.status.code(), Some(0));
    assert!(out.stderr.is_empty());
    let text = String::from_utf8(out.stdout).unwrap();
    let facts: serde_json::Value = serde_json::from_str(text.trim_end_matches('\n')).unwrap();
    assert_eq!(facts.as_object().map(|keys| keys.len()), Some(4));
}

#[test]
fn any_other_call_prints_nothing_on_stdout_and_exits_2() {
    for args in [&[][..], &["hook", "PreToolUse"], &["rules"]] {
        let out = guard(args);
        assert_eq!(out.status.code(), Some(2), "{args:?}");
        assert!(out.stdout.is_empty());
        assert_eq!(String::from_utf8(out.stderr).unwrap().lines().count(), 1);
    }
}

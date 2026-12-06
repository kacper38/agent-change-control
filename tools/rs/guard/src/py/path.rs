//! Twin of `posixpath` in the functions the guard calls: `basename`, `dirname`, `join`, `isabs`,
//! `normpath`, `abspath`, `relpath`, `commonpath` and `expanduser`. Text only: the working folder
//! and `HOME` are arguments, nothing reads the file system. The `ValueError` of `relpath` and
//! `commonpath` is an error value. `expanduser` of `~name`, or of `~` with no `HOME`, needs the
//! password database, which the three crates do not reach: the twin answers None, "cannot say".

use serde_json::{Value as J, json};

/// Python's `ValueError` of `relpath` (no path) and `commonpath` (none given, or absolute and
/// relative mixed).
#[derive(Debug, PartialEq)]
pub struct ValueError;

pub fn isabs(p: &str) -> bool {
    p.starts_with('/')
}

pub fn basename(p: &str) -> &str {
    &p[p.rfind('/').map_or(0, |i| i + 1)..]
}

pub fn dirname(p: &str) -> &str {
    let head = &p[..p.rfind('/').map_or(0, |i| i + 1)];
    if head.chars().any(|c| c != '/') {
        head.trim_end_matches('/')
    } else {
        head
    }
}

pub fn join(a: &str, rest: &[&str]) -> String {
    let mut path = a.to_string();
    for b in rest {
        if b.starts_with('/') || path.is_empty() {
            path = b.to_string();
        } else {
            if !path.ends_with('/') {
                path.push('/');
            }
            path.push_str(b);
        }
    }
    path
}

pub fn normpath(p: &str) -> String {
    if p.is_empty() {
        return ".".into();
    }
    let initial = match (p.starts_with("//"), p.starts_with("///"), isabs(p)) {
        (true, false, _) => 2,
        (_, _, true) => 1,
        _ => 0,
    };
    let mut comps: Vec<&str> = Vec::new();
    for comp in p.split('/').filter(|c| !c.is_empty() && *c != ".") {
        if comp != ".." || (initial == 0 && comps.is_empty()) || comps.last() == Some(&"..") {
            comps.push(comp);
        } else {
            comps.pop();
        }
    }
    let out = "/".repeat(initial) + &comps.join("/");
    if out.is_empty() { ".".into() } else { out }
}

pub fn abspath(p: &str, cwd: &str) -> String {
    if isabs(p) {
        normpath(p)
    } else {
        normpath(&join(cwd, &[p]))
    }
}

fn parts(abs: &str) -> Vec<&str> {
    let tail = abs.trim_start_matches('/');
    if tail.is_empty() {
        Vec::new()
    } else {
        tail.split('/').collect()
    }
}

pub fn relpath(path: &str, start: &str, cwd: &str) -> Result<String, ValueError> {
    if path.is_empty() {
        return Err(ValueError);
    }
    let (start, path) = (abspath(start, cwd), abspath(path, cwd));
    let (s, p) = (parts(&start), parts(&path));
    let i = s.iter().zip(&p).take_while(|(a, b)| a == b).count();
    let mut rel = vec![".."; s.len() - i];
    rel.extend(&p[i..]);
    Ok(if rel.is_empty() {
        ".".into()
    } else {
        rel.join("/")
    })
}

pub fn commonpath(paths: &[&str]) -> Result<String, ValueError> {
    let abs = isabs(paths.first().ok_or(ValueError)?);
    if paths.iter().any(|p| isabs(p) != abs) {
        return Err(ValueError);
    }
    let all: Vec<Vec<&str>> = paths
        .iter()
        .map(|p| {
            p.split('/')
                .filter(|c| !c.is_empty() && *c != ".")
                .collect()
        })
        .collect();
    let (s1, s2) = (all.iter().min().unwrap(), all.iter().max().unwrap());
    let i = s1.iter().zip(s2).take_while(|(a, b)| a == b).count();
    Ok(if abs { "/" } else { "" }.to_string() + &s1[..i].join("/"))
}

/// None: Python would ask the password database (`~name`, or `~` with no `HOME`).
pub fn expanduser(path: &str, home: Option<&str>) -> Option<String> {
    if !path.starts_with('~') {
        return Some(path.into());
    }
    let i = path[1..].find('/').map_or(path.len(), |j| j + 1);
    if i != 1 {
        return None;
    }
    let out = home?.trim_end_matches('/').to_string() + &path[i..];
    Some(if out.is_empty() { "/".into() } else { out })
}

/// The vectors' `fn` and arguments; None: not a path function, or a form it does not take.
pub(super) fn answer(f: &str, args: &[J]) -> Option<J> {
    let s = |i: usize| args.get(i).and_then(J::as_str);
    let err = |r: Result<String, ValueError>| r.map_or(json!({"raises": "ValueError"}), J::from);
    Some(match (f, args.len()) {
        ("path.basename", 1) => J::from(basename(s(0)?)),
        ("path.dirname", 1) => J::from(dirname(s(0)?)),
        ("path.isabs", 1) => J::from(isabs(s(0)?)),
        ("path.join", 1..) => {
            let rest: Option<Vec<&str>> = (1..args.len()).map(s).collect();
            J::from(join(s(0)?, &rest?))
        }
        ("path.normpath", 1) => J::from(normpath(s(0)?)),
        ("path.abspath", 2) => J::from(abspath(s(0)?, s(1)?)),
        ("path.relpath", 3) => err(relpath(s(0)?, s(1)?, s(2)?)),
        ("path.commonpath", 2) => err(commonpath(&[s(0)?, s(1)?])),
        ("path.expanduser", 2) => expanduser(s(0)?, s(1)).map_or(json!({"needs": "pwd"}), J::from),
        _ => return None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// No vector can say what Python answers here: the answer is the host's password database.
    #[test]
    fn expanduser_cannot_say_where_python_asks_the_password_database() {
        assert_eq!(expanduser("~", None), None);
        assert_eq!(expanduser("~root/x", Some("/h")), None);
        assert_eq!(commonpath(&[]), Err(ValueError));
    }
}

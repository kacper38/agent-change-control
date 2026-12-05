//! Twin of POSIX-mode `shlex` as the guard calls it: one lexer after `shlex.shlex.read_token`
//! with `whitespace_split` and no commenters, which takes the white space and the punctuation
//! characters, for `shlex.split(text, posix=True)` and for `_hi_lex`'s configuration; and
//! `shlex.quote`.

use serde_json::{Value as J, json};

/// Python's two `ValueError`s of the lexer.
#[derive(Debug, PartialEq)]
pub enum Error {
    NoClosingQuotation,
    NoEscapedCharacter,
}

impl Error {
    pub fn message(&self) -> &'static str {
        match self {
            Error::NoClosingQuotation => "No closing quotation",
            Error::NoEscapedCharacter => "No escaped character",
        }
    }
}

/// `read_token`'s states; an escape remembers the quote it stands in (None: a word).
#[derive(Clone, Copy)]
enum State {
    Space,
    Word,
    Punct,
    Quote(char),
    Escape(Option<char>),
    End,
}

/// The tokens of `shlex.shlex(text, posix=True, punctuation_chars=punct)` with `whitespace`,
/// `whitespace_split` and no commenters, in order.
pub fn tokens(text: &str, whitespace: &str, punct: &str) -> Result<Vec<String>, Error> {
    let (mut chars, mut back, mut state, mut out) = (text.chars(), None, State::Space, Vec::new());
    loop {
        let (mut token, mut quoted) = (String::new(), false);
        loop {
            let next = back.take().or_else(|| chars.next());
            match (state, next) {
                (State::End, _) => break,
                (State::Quote(_), None) => return Err(Error::NoClosingQuotation),
                (State::Escape(_), None) => return Err(Error::NoEscapedCharacter),
                (_, None) => {
                    state = State::End;
                    break;
                }
                (State::Space | State::Word | State::Punct, Some(c)) if whitespace.contains(c) => {
                    state = State::Space;
                    if !token.is_empty() || quoted {
                        break;
                    }
                }
                (State::Space | State::Word, Some('\\')) => state = State::Escape(None),
                (State::Space | State::Punct, Some(c)) if punct.contains(c) => {
                    token.push(c);
                    state = State::Punct;
                }
                (State::Space | State::Word, Some(c @ ('\'' | '"'))) => state = State::Quote(c),
                (State::Space | State::Word, Some(c)) if !punct.contains(c) => {
                    token.push(c);
                    state = State::Word;
                }
                (State::Word | State::Punct, Some(c)) => {
                    back = Some(c);
                    state = State::Space;
                    if !token.is_empty() || quoted {
                        break;
                    }
                }
                (State::Quote(q), Some(c)) => {
                    quoted = true;
                    match c {
                        _ if c == q => state = State::Word,
                        '\\' if q == '"' => state = State::Escape(Some(q)),
                        _ => token.push(c),
                    }
                }
                (State::Escape(within), Some(c)) => {
                    // inside double quotes only the quote and the backslash are escaped
                    if within.is_some_and(|q| c != '\\' && c != q) {
                        token.push('\\');
                    }
                    token.push(c);
                    state = within.map_or(State::Word, State::Quote);
                }
                (State::Space, Some(_)) => unreachable!("every character is taken above"),
            }
        }
        if token.is_empty() && !quoted {
            return Ok(out);
        }
        out.push(token);
    }
}

/// `shlex.split(text, posix=True)`.
pub fn split(text: &str) -> Result<Vec<String>, Error> {
    tokens(text, " \t\r\n", "")
}

/// `shlex.quote`: as it is when every character is `[A-Za-z0-9_@%+=:,./-]`, else single-quoted.
pub fn quote(s: &str) -> String {
    let safe = |c: char| c.is_ascii_alphanumeric() || "_@%+=:,./-".contains(c);
    if s.is_empty() {
        "''".into()
    } else if s.chars().all(safe) {
        s.into()
    } else {
        format!("'{}'", s.replace('\'', "'\"'\"'"))
    }
}

/// The vectors' `fn` and arguments; None: not a `shlex` entry, or a form it does not take.
pub(super) fn answer(f: &str, args: &[J]) -> Option<J> {
    let s = |i: usize| args.get(i).and_then(J::as_str);
    let err = |r: Result<Vec<String>, Error>| {
        r.map_or_else(
            |e| json!({"message": e.message(), "raises": "ValueError"}),
            J::from,
        )
    };
    Some(match (f, args.len()) {
        ("shlex.split", 1) => err(split(s(0)?)),
        ("shlex.lex", 3) => err(tokens(s(0)?, s(1)?, s(2)?)),
        ("shlex.quote", 1) => J::from(quote(s(0)?)),
        _ => return None,
    })
}

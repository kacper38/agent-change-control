# Round 2 for part 2 of item #119: the guard's Rust rows

Asked of the same worker after its first result (head `dd6fbf0`). The orchestrator read the change to `guard.py`
and the report's open risks before writing this. Paths and rules are those of `brief-2-guard-rows.md`; what is not
named here does not change. Three things change, and the recorded answers follow.

## 1. The box: a Rust call is logged, an install stays denied

The brief said the new rows are silent in a box. That was wrong, as your first risk says: the box turns every ask
of `host-install` into a deny, so a box could run no `cargo` at all, and the later steps of the port are built in
boxes and need it (to format, to run one test). The decision:

- In a box an ask of the new rows (a Rust call) is logged: the call runs and a `logged` line records it, as an
  edit of a guard path is there. Why it may run: the reason to ask on the host is a download onto the developer's
  machine; a box has a route to the model API and GitHub only (`tools/box/firewall.py`) and is thrown away.
- The rule's old asks stay a deny in a box, `cargo install`, `cargo add` and `rustup toolchain install` among
  them. The entry of `host-install` in `BOX_TABLE` stays `deny`, with this one exception named beside it, in the
  way `delete-guard` has `_box_local_delete`. The table's words (`log`, `merge`, `deny`) stay.
- An install ask anywhere in the command line wins over a Rust call: `cargo build && cargo install ripgrep`,
  `cargo test; npm ci`, `cargo build && sh -c 'pip install x'`. On the host such a line gets the install's
  reason, byte for byte as 0.12.2 gives it; in a box it is denied. So the Rust ask is given only when the rule
  finds no install in the whole line, nested forms included as far as the rule reads them.
- An ask the reader gives because it could not read the line stays what it is today, in every profile.
- The cloud profile does not change. Say in the report what a cloud session gets for `cargo build` under `auto`
  and under `ask`.
- Rows: in a box each head logged; the old install rows denied; the three lines above denied in a box and with
  the install's reason on the host. The lists of `test_never_weaker.py`, `test_guard_0120.py` and
  `test_box_profile.py` follow where they must (silent to logged is a stricter answer there already).

## 2. More heads: the other rustup proxies and the installer

A proxy may download whatever its name. Beside `cargo`, `rustc` and `cargo-<tool>`, the pinned image's
`/usr/local/cargo/bin` holds `rustdoc`, `rustfmt`, `clippy-driver`, `rust-analyzer`, `rust-gdb`, `rust-gdbgui`,
`rust-lldb` and `rls` (read on 2026-11-28). Those eight and the installer `rustup-init` ask as `rustc` does: the
same gate, the same folding of capitals, the same box answer. Rows for each; a fixture in both harness shapes for
`rustfmt` and `rustup-init`.

## 3. The reason names the head, not a verb

`cargo --config x.toml build` shows "`cargo x.toml`" today, your fifth risk. The ask is about the head, whatever
follows it: the reason names the head as typed and a `+<toolchain>` when one stands directly behind it
("`cargo` may download ...", "`cargo +nightly` may download ..."), and no verb. The search for a verb goes.

## The recorded answers

Recorded again with the guard in place, in a commit of its own that holds only
`golden/guard-0.12.3.jsonl`; its message names the command and the counts. The floors rise with the rule's commit.
The version stays 0.12.3, and the Rust program's constant with it.

## Planted breaks

Each tried in a copy in the scratch folder and each failing a test of the suite: the box exception taken out
(a box row that expects `logged` fails); an install no longer wins over a Rust call in one line (the box row of
`cargo build && cargo install ripgrep` fails); `rustfmt` taken out of the heads; the `+<toolchain>` no longer read.

## Done evidence

The seven lines of the brief again, all with exit code 0, with `c877a38..HEAD` in line 7, and `result.json` for
the new head.

## Report

At most 20 lines: the commits; the counts of rows, fixtures and conformance cases; the reason text in full; what a
cloud session gets; the planted breaks with the test that caught each; anything done otherwise and why.

## Size limit

At most 3 commits (the rule with its rows; the recorded answers; one more only if needed); at most 45 changed
lines in `guard.py` and 160 new lines of tests outside fixtures; nothing rewritten, nothing pushed. Stop and
report at 110 tool calls.

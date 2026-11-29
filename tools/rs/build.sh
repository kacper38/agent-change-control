#!/bin/sh
# tools/rs/build.sh -- the one way to build the Rust workspace in tools/rs (tracker item #119).
# POSIX sh: runs under dash and under macOS /bin/sh. It downloads nothing and installs nothing.
#
#   build.sh build    the release program, put at tools/rs/bin/guard by one rename in that folder
#   build.sh test     cargo test
#   build.sh clippy   cargo clippy on every target, warnings are errors
#   build.sh fmt      cargo fmt --check: reports, changes no file
#
# In order:
#   1. The compiler: the pin is tools/rs/toolchain. It takes the first folder that holds a cargo and a rustc whose
#      `--version` both name exactly the pin, and calls them by their full paths: first the folders on PATH, then
#      ${RUSTUP_HOME:-$HOME/.rustup}/toolchains/*/bin. A folder of rustup proxies (it holds rustup, or its cargo
#      and rustc are the same file) is never run: a proxy may download. No such folder: refused, naming the pin
#      and what was found.
#   2. Refused when a .cargo/config.toml or .cargo/config lies in a folder above tools/rs, a config.toml or config
#      in cargo's home tools/rs/.cargo-home, or anything but config.toml in tools/rs/.cargo (cargo 1.100.0 prefers a
#      `config` there and drops config.toml): cargo would read it, and the source digest does not cover it.
#   3. The lock tools/rs/target/build.lock: a folder holding one token, named `free` while the lock is free and
#      `held.<pid>` while a call holds it. Taking it, giving it back (on EXIT, HUP, INT, TERM) and taking over a
#      token whose holder is gone are each one rename of that token, so one rename decides who holds it and nothing
#      is ever deleted. The lock saves work: a second call waits, then finds the work done. What keeps a reader from
#      a half-written program is the rename of step 6. A token with the caller's own pid is the caller's (an earlier
#      process of that number left it). The wait ends after lock_wait seconds: a token whose pid is alive but no build
#      (the numbers repeat in a container and wrap on a host) is refused, with the one mv that frees it by hand.
#   4. Refused when anything under guard/ (every verb) or vendor/ (build, test, clippy) is neither a regular file
#      nor a folder: cargo follows a link, which find -type f and so the hashes below do not see.
#      build, test, clippy: every file under vendor/ is compared with vendor.sha256; a changed, missing or extra
#      file is refused, the first ones named.
#   5. cargo runs with --offline --locked (fmt: cargo-fmt takes neither; offline comes from .cargo/config.toml)
#      in an environment built from nothing: PATH (the toolchain folder, /usr/bin, /bin), HOME and CARGO_HOME
#      (tools/rs/.cargo-home), CARGO_TARGET_DIR (tools/rs/target), RUSTC (full path), TMPDIR (tools/rs/target/tmp),
#      the toolchain's lib folder as DYLD_FALLBACK_LIBRARY_PATH (macOS) or LD_LIBRARY_PATH (elsewhere), as rustup
#      sets it (rust-objcopy, which strips the release program on macOS, finds libLLVM so), and the build facts
#      the program holds: GUARD_LOCK_SHA256 (of Cargo.lock), GUARD_RUSTC (the line
#      `rustc --version` gave), GUARD_SOURCE_SHA256 (the source digest) and GUARD_TARGET (the host triple).
#   6. build: the program is copied to a temporary name of this process in tools/rs/bin, then renamed to guard.
#
# The source digest: the SHA-256 of the lines "<sha256 of the file>  <path relative to tools/rs>", sorted by path
# in byte order, over Cargo.toml, Cargo.lock, toolchain, .cargo/config.toml, build.sh, vendor.sha256 (it stands
# for vendor/) and every file under guard/.
# Exit: 0 done, 1 refused or failed, 2 usage.
set -eu

say() { printf 'build.sh: %s\n' "$*" >&2; }
refuse() { say "refused: $*"; exit 1; }

case ${1:-} in
    build | test | clippy | fmt) verb=$1 ;;
    *) say "usage: build.sh build|test|clippy|fmt"; exit 2 ;;
esac
[ $# -eq 1 ] || { say "usage: build.sh build|test|clippy|fmt"; exit 2; }

root=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
cd "$root" || exit 1
target=$root/target
cargo_home=$root/.cargo-home
work=$target/build-sh

[ -f toolchain ] || refuse "tools/rs/toolchain is missing"
pin=$(cat toolchain)
case $pin in
    *[!0-9.]* | '' | .* | *. | *..*) refuse "tools/rs/toolchain must hold one version such as 1.100.0, not '$pin'" ;;
esac

if command -v sha256sum > /dev/null 2>&1; then
    SHA=sha256sum
elif command -v shasum > /dev/null 2>&1; then
    SHA='shasum -a 256'
else
    refuse "neither sha256sum nor shasum is on PATH"
fi

# --- 1. the compiler of the pin ------------------------------------------------------------------------------
found=''
tc=''
note() { found="$found
    $1"; }
consider() {
    [ -f "$1/cargo" ] && [ -x "$1/cargo" ] && [ -f "$1/rustc" ] && [ -x "$1/rustc" ] || return 1
    if [ -e "$1/rustup" ] || [ -e "$1/rustup-init" ] || cmp -s "$1/cargo" "$1/rustc"; then
        note "$1: rustup proxies, not run"
        return 1
    fi
    rv=$(env -i PATH=/usr/bin:/bin "$1/rustc" --version 2> /dev/null) || rv="rustc --version failed"
    cv=$(env -i PATH=/usr/bin:/bin HOME="$cargo_home" CARGO_HOME="$cargo_home" "$1/cargo" --version 2> /dev/null) ||
        cv="cargo --version failed"
    case $rv in "rustc $pin" | "rustc $pin "*) ;; *) note "$1: $rv"; return 1 ;; esac
    case $cv in "cargo $pin" | "cargo $pin "*) ;; *) note "$1: $rv, but $cv"; return 1 ;; esac
    tc=$1
    rustc_line=$rv
}
set -f
old_ifs=$IFS
IFS=:
for dir in $PATH; do
    case $dir in /*) consider "$dir" && break ;; esac
done
IFS=$old_ifs
set +f
if [ -z "$tc" ]; then
    for dir in "${RUSTUP_HOME:-${HOME:-}/.rustup}"/toolchains/*/bin; do
        [ -d "$dir" ] && consider "$dir" && break
    done
fi
[ -n "$tc" ] || refuse "no folder holds a cargo and a rustc of the pin $pin (tools/rs/toolchain); found:${found:-
    nothing on PATH or under ${RUSTUP_HOME:-${HOME:-}/.rustup}/toolchains}
  install that toolchain (rustup toolchain install $pin); build.sh never runs rustup"

# --- 2. no cargo configuration from above tools/rs -----------------------------------------------------------
dir=$(dirname -- "$root")
while :; do
    for f in "$dir/.cargo/config.toml" "$dir/.cargo/config"; do
        [ ! -e "$f" ] || refuse "cargo would read $f, which lies above tools/rs; move it away"
    done
    [ "$dir" != / ] || break
    dir=$(dirname -- "$dir")
done
for f in .cargo/* .cargo/.[!.]* .cargo/..?*; do
    [ "$f" = .cargo/config.toml ] || { [ ! -e "$f" ] && [ ! -L "$f" ]; } ||
        refuse "tools/rs/$f: tools/rs/.cargo may hold config.toml only; cargo would read what lies beside it"
done

# --- 3. the lock -----------------------------------------------------------------------------------------------
mkdir -p "$target" "$cargo_home"
lock=$target/build.lock
held=$lock/held.$$
locked=''
release() { [ -z "$locked" ] || mv -f -- "$held" "$lock/free" 2> /dev/null || :; }
trap release EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
# The first call in a tree makes the folder with its token under a name of its own and renames it into place; the
# folder of a second first call lands inside build.lock, where no token is looked for.
if [ ! -d "$lock" ]; then
    mkdir -p "$lock.new.$$" && : > "$lock.new.$$/free" && mv -- "$lock.new.$$" "$lock" || :
fi
[ -d "$lock" ] || refuse "cannot make the lock $lock"
lock_wait=300
waited=0
while ! mv -- "$lock/free" "$held" 2> /dev/null; do
    if [ -e "$held" ]; then
        say "the lock's token carries this call's pid $$, left by an earlier process: going on as its holder"
        break
    fi
    token="$lock/held.<pid>"
    for name in "$lock"/held.*; do
        pid=${name##*/held.}
        case $pid in '' | *[!0-9]*) continue ;; esac
        token=$name
        if ! kill -0 "$pid" 2> /dev/null && mv -- "$name" "$held" 2> /dev/null; then
            say "the lock's holder (pid $pid) is gone: took the lock over"
            break 2
        fi
    done
    [ "$waited" -lt "$lock_wait" ] || refuse "no lock after $lock_wait s: $token names a live pid. If no build is \
running, free the lock by hand: mv '$token' '$lock/free'"
    [ "$waited" -gt 0 ] || say "waiting for the lock $lock"
    waited=$((waited + 1))
    sleep 1
done
locked=1
mkdir -p "$work" "$target/tmp"
for f in "$cargo_home/config.toml" "$cargo_home/config"; do
    if [ -e "$f" ] || [ -L "$f" ]; then
        refuse "cargo would read $f, which the source digest does not cover; move it away"
    fi
done

# Refuses when anything under the folder $1 is neither a regular file nor a folder, naming the first ones.
only_files() {
    find "$1" ! -type f ! -type d > "$work/$1.odd" || refuse "cannot list tools/rs/$1/"
    [ -s "$work/$1.odd" ] || return 0
    refuse "tools/rs/$1/ holds what is neither a regular file nor a folder (cargo follows a link, the hashes do not):
$(LC_ALL=C sort "$work/$1.odd" | head -n 5 | sed 's/^/    /')"
}
only_files guard

# --- 4. the vendored crates ------------------------------------------------------------------------------------
# "<sha256>  <path>" per file, sorted by path in byte order; $SHA is a command and its flags, split on purpose.
vendor_sums() {
    # shellcheck disable=SC2086
    find vendor -type f -exec $SHA {} + > "$1.raw" || refuse "cannot hash the files under vendor/"
    LC_ALL=C sort -t ' ' -k 3 "$1.raw" > "$1"
}
check_vendor() {
    [ -f vendor.sha256 ] || refuse "tools/rs/vendor.sha256 is missing"
    [ -d vendor ] || refuse "tools/rs/vendor/ is missing"
    only_files vendor
    vendor_sums "$work/vendor.now"
    cmp -s vendor.sha256 "$work/vendor.now" && return 0
    awk 'NR == FNR { want[substr($0, 67)] = substr($0, 1, 64); next }
         { path = substr($0, 67); seen[path] = 1
           if (!(path in want)) print "extra   " path; else if (want[path] != substr($0, 1, 64)) print "changed " path }
         END { for (path in want) if (!(path in seen)) print "missing " path }' \
        vendor.sha256 "$work/vendor.now" | LC_ALL=C sort -b -k 2 > "$work/vendor.diff"
    count=$(wc -l < "$work/vendor.diff" | tr -d ' ')
    [ "$count" -gt 0 ] || refuse "vendor.sha256 is not in the form vendor.sh writes"
    refuse "vendor/ differs from vendor.sha256 in $count file(s); the first ones:
$(head -n 5 "$work/vendor.diff" | sed 's/^/    /')
  vendor/ is made only by vendor.sh"
}
case $verb in build | test | clippy) check_vendor ;; esac

# --- 5. cargo --------------------------------------------------------------------------------------------------
for f in Cargo.toml Cargo.lock .cargo/config.toml vendor.sha256; do
    [ -f "$f" ] || refuse "tools/rs/$f is missing"
done
# shellcheck disable=SC2086
{ $SHA Cargo.toml Cargo.lock toolchain .cargo/config.toml build.sh vendor.sha256 &&
    find guard -type f -exec $SHA {} +; } > "$work/source.raw" || refuse "cannot hash the sources"
LC_ALL=C sort -t ' ' -k 3 "$work/source.raw" > "$work/source.lines"
# shellcheck disable=SC2086
source_sum=$($SHA < "$work/source.lines" | cut -c 1-64)
# shellcheck disable=SC2086
lock_sum=$($SHA < Cargo.lock | cut -c 1-64)
for sum in "$source_sum" "$lock_sum"; do
    case $sum in *[!0-9a-f]* | '') refuse "cannot hash the sources" ;; esac
    [ ${#sum} -eq 64 ] || refuse "cannot hash the sources"
done
triple=$(env -i PATH=/usr/bin:/bin "$tc/rustc" -vV | sed -n 's/^host: //p')
[ -n "$triple" ] || refuse "$tc/rustc -vV names no host triple"
case $(uname -s) in Darwin) lib_var=DYLD_FALLBACK_LIBRARY_PATH ;; *) lib_var=LD_LIBRARY_PATH ;; esac

run_cargo() {
    env -i PATH="$tc:/usr/bin:/bin" HOME="$cargo_home" CARGO_HOME="$cargo_home" CARGO_TARGET_DIR="$target" \
        RUSTC="$tc/rustc" TMPDIR="$target/tmp" "$lib_var=$(dirname -- "$tc")/lib" GUARD_LOCK_SHA256="$lock_sum" GUARD_RUSTC="$rustc_line" \
        GUARD_SOURCE_SHA256="$source_sum" GUARD_TARGET="$triple" "$tc/cargo" "$@" ||
        { status=$?; say "cargo $verb failed (exit $status)"; exit 1; }
}
say "cargo $verb with $tc ($rustc_line)"
case $verb in
    build) run_cargo build --offline --locked --release ;;
    test) run_cargo test --offline --locked ;;
    clippy) run_cargo clippy --offline --locked --all-targets -- -D warnings ;;
    fmt) run_cargo fmt --all --check ;;
esac

if [ "$verb" = build ]; then
    built=$target/release/guard
    [ -f "$built" ] || refuse "cargo built no $built"
    mkdir -p bin
    if cmp -s "$built" bin/guard; then
        say "tools/rs/bin/guard is up to date"
    else
        new=bin/.guard.new.$$
        cp -- "$built" "$new"
        chmod 755 "$new"
        mv -f -- "$new" bin/guard
        say "built tools/rs/bin/guard"
    fi
fi

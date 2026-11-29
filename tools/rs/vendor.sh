#!/bin/sh
# tools/rs/vendor.sh -- make tools/rs/vendor/ again; the one place a crate is downloaded (tracker item #119).
# POSIX sh; needs docker. Every download happens in a container of the pinned image below, with the network on;
# the host downloads and installs nothing.
#
#   vendor.sh          resolve Cargo.lock only when none exists, run `cargo vendor --locked --versioned-dirs`,
#                      write vendor.sha256; refuses when vendor/ exists (move it away first: nothing is deleted)
#   vendor.sh check    vendor again into a folder inside the container and compare it byte for byte with
#                      vendor/, vendor.sha256 and Cargo.lock; exit 1 on any difference
#
# The container runs as the calling user, so the files it writes belong to that user. The workspace is copied
# into the container first: the committed .cargo/config.toml points cargo at vendor/ and forbids the network.
# Exit: 0 done (or no difference), 1 refused, failed or different, 2 usage.
set -eu

IMAGE='rust:1.100.0-slim-bookworm@sha256:bb875b0f8ce726053e259034848c471840e96bfe591fd52556178ae9a05e6126'

say() { printf 'vendor.sh: %s\n' "$*" >&2; }
refuse() { say "refused: $*"; exit 1; }

# "<sha256>  <path>" for every file under vendor/ of the current folder, sorted by path in byte order
sums() {
    find vendor -type f -exec sha256sum {} + > "$1.raw"
    LC_ALL=C sort -t ' ' -k 3 "$1.raw" > "$1"
}

# The compiler of the pin inside the image, by its full path: the rustup proxy on the image's PATH is not used.
image_cargo() {
    for bin in /usr/local/rustup/toolchains/*/bin; do
        case $("$bin/rustc" --version 2>/dev/null || :) in
            "rustc $1 "*) printf '%s\n' "$bin/cargo"; return 0 ;;
        esac
    done
    refuse "no rustc $1 under /usr/local/rustup/toolchains in the image"
}

# Runs in the container that the host side starts; /src is tools/rs (read-only for check).
inside() {
    [ -f /.dockerenv ] || refuse "'inside' runs only in the container that vendor.sh starts"
    mode=$1
    pin=$(cat /src/toolchain)
    cargo=$(image_cargo "$pin")
    work=$(mktemp -d)
    cp /src/Cargo.toml "$work/"
    cp -R /src/guard "$work/guard"
    if [ -f /src/Cargo.lock ]; then
        cp /src/Cargo.lock "$work/"
    elif [ "$mode" = check ]; then
        refuse "there is no Cargo.lock to check"
    else
        say "no Cargo.lock: resolving one"
        (cd "$work" && "$cargo" generate-lockfile)
    fi
    (cd "$work" && "$cargo" vendor --locked --versioned-dirs vendor > /dev/null)
    (cd "$work" && sums vendor.sha256)

    if [ "$mode" = write ]; then
        [ -e /src/vendor ] && refuse "tools/rs/vendor appeared while vendoring"
        cp -R "$work/vendor" /src/vendor
        [ -f /src/Cargo.lock ] || cp "$work/Cargo.lock" /src/Cargo.lock
        (cd /src && sums "$work/written.sha256")
        cmp -s "$work/written.sha256" "$work/vendor.sha256" || refuse "the copy of vendor/ differs from what cargo wrote"
        cp "$work/vendor.sha256" /src/vendor.sha256
        say "wrote vendor/ ($(wc -l < /src/vendor.sha256 | tr -d ' ') files), vendor.sha256 and Cargo.lock"
        return 0
    fi

    status=0
    if ! diff -r -q /src/vendor "$work/vendor" > "$work/tree.diff"; then
        say "vendor/ differs from a fresh vendor (first lines of diff -r -q, committed then fresh):"
        head -n 10 "$work/tree.diff" >&2
        status=1
    fi
    for f in vendor.sha256 Cargo.lock; do
        if ! cmp -s "/src/$f" "$work/$f"; then
            say "$f differs from a fresh vendor (first lines of diff, committed then fresh):"
            diff "/src/$f" "$work/$f" | head -n 10 >&2 || :
            status=1
        fi
    done
    [ "$status" -eq 0 ] && say "no difference: vendor/, vendor.sha256 and Cargo.lock are as a fresh vendor makes them"
    return "$status"
}

root=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
case ${1:-} in
    '') mode='write' ;;
    check) mode=check ;;
    inside) [ $# -eq 2 ] || exit 2; inside "$2"; exit ;;
    *) say "usage: vendor.sh [check]"; exit 2 ;;
esac
[ $# -le 1 ] || { say "usage: vendor.sh [check]"; exit 2; }

pin=$(cat "$root/toolchain")
case $IMAGE in
    "rust:$pin-"*) ;;
    *) refuse "the image $IMAGE does not carry the pin $pin of tools/rs/toolchain" ;;
esac
command -v docker > /dev/null 2>&1 || refuse "docker is not on PATH"
if [ "$mode" = write ] && [ -e "$root/vendor" ]; then
    refuse "tools/rs/vendor exists; vendor.sh deletes nothing: move it away first"
fi

mount="$root:/src"
[ "$mode" = check ] && mount="$mount:ro"
exec docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e CARGO_HOME=/tmp/cargo-home \
    -v "$mount" -w /src "$IMAGE" sh /src/vendor.sh inside "$mode"

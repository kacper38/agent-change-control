"""Make two commit objects for the first review of item #119, whose whole diff is far over the review's size screen.
B' = the tree of <base> with the generated paths as they are at HEAD (the vendored crates, their digest list, the
lock file, the recorded conformance answers, the fixture files, the two rewritten baselines); H' = the tree of
HEAD, with B' as its parent. The diff B'...H' is then exactly what was written by hand. Nothing is checked out and
no ref is written: the two objects are reachable only by their names, which this prints.
usage: review-scratch-base.py <worktree> <base commit> <scratch index file (must not exist)>"""
import os
import subprocess
import sys

worktree, base, index = sys.argv[1:4]
GENERATED = ("tools/rs/vendor/", "tools/rs/vendor.sha256", "tools/rs/Cargo.lock",
             "tools/guard/tests/conformance/golden/", "tools/guard/tests/fixtures/",
             "tools/guard/tests/baseline-0.10.0.jsonl", "tools/guard/tests/baseline-0.11.0.jsonl")
if os.path.exists(index):
    sys.exit(f"{index} exists; name a fresh file")


def git(*args: str, data: bytes = b"", env: dict = None) -> bytes:
    done = subprocess.run(["git", "-C", worktree, *args], input=data, capture_output=True, env=env)
    if done.returncode != 0:
        sys.exit(f"git {' '.join(args)}: {done.stderr.decode('utf-8', 'replace').strip()}")
    return done.stdout


def generated(path: bytes) -> bool:
    text = path.decode("utf-8", "surrogateescape")
    return any(text == g or (g.endswith("/") and text.startswith(g)) for g in GENERATED)


def entries(commit: str) -> list:
    """(b'<mode> <type> <sha>', path) for every blob of the commit's tree"""
    out = []
    for record in git("ls-tree", "-r", "-z", commit).split(b"\0"):
        if record:
            meta, path = record.split(b"\t", 1)
            out.append((meta, path))
    return out


head = git("rev-parse", "HEAD").decode().strip()
base_sha = git("rev-parse", f"{base}^{{commit}}").decode().strip()
kept = [e for e in entries(base_sha) if not generated(e[1])]
taken = [e for e in entries(head) if generated(e[1])]
env = dict(os.environ, GIT_INDEX_FILE=index)
git("update-index", "-z", "--index-info", data=b"".join(meta + b"\t" + path + b"\0" for meta, path in kept + taken),
    env=env)
tree = git("write-tree", env=env).decode().strip()
b_prime = git("commit-tree", tree, "-p", base_sha, "-m",
              f"review base for item #119: {base_sha[:7]} with the generated files of {head[:7]}\n").decode().strip()
head_tree = git("rev-parse", f"{head}^{{tree}}").decode().strip()
h_prime = git("commit-tree", head_tree, "-p", b_prime, "-m",
              f"review head for item #119: the tree of {head[:7]}\n").decode().strip()
print(f"head {head} tree {head_tree}")
print(f"base {base_sha}: {len(kept)} files kept, {len(taken)} generated files taken from the head")
print(f"B' {b_prime}")
print(f"H' {h_prime}")
print("diff B'..H' in characters:", len(git("diff", b_prime, h_prime).decode("utf-8", "replace")))
print("files in it:", len(git("diff", "--name-only", b_prime, h_prime).splitlines()))

#!/usr/bin/env python3
"""Plan probe (d) for the box (item #139, Phase 3 step 3.2c): how long a cold and a warm `build.sh build` of tools/rs
take in a container of the box's image, with no network and as the box's user, and whether the four verbs of build.sh
pass.

  python3 probe-d.py IMAGE REPO_ROOT

IMAGE is a box image (agent-box:<SHA>). It is looked up first, so an unknown image ends the probe before anything is
exported or run. The sources are `git archive` of tools/rs at the commit HEAD of REPO_ROOT names, exported into a new
folder under the system's temporary folder and mounted read-only. Inside the container they are copied to /tmp/rs,
which must not exist before, and the probe stops when the copy holds target/, .cargo-home/ or bin/: build.sh keeps its
target folder and cargo home inside tools/rs, so the first build is cold. Each time is of build.sh as a whole, its
hash checks included. The container gets the arguments of the real build, the list argv in build_judge_program of
tools/box/box.py at this head: --rm, --network none, --user 1000:1000, --entrypoint timeout, --security-opt
no-new-privileges, --cap-drop ALL, --pids-limit 512, -e HOME=/tmp, and after the image -k 10 600 sh -c with this
probe's script in place of the build's. So the whole probe ends at 600 s, killed 10 s later. Only the mounts differ:
the build mounts the judge read-only at /judge and its output folder writable at /out and hands both to its script;
the probe mounts the exported sources read-only at /src and nothing else. No token. After the four verbs: the
built program's `version` and `build`, then one attempt to reach a crate registry, said in words.

Standard output is the record: the run time in UTC, the sha256 of this script, the image by tag and id, the commit,
then all the container prints. It names no path of this machine; the exported folder's path goes to standard error.
The script deletes nothing: the exported folder stays (the container goes, by docker run --rm).
Exit code: 0 when every verb (the four of build.sh, the program's two) exits 0, 1 otherwise or when a step on the host
fails, 2 usage.
"""
import datetime
import hashlib
import subprocess
import sys
import tempfile

INSIDE = r"""
set -u
exec 2>&1
bad=0
run() {
  label=$1
  shift
  start=$(date +%s.%N)
  "$@" > /tmp/out.txt 2>&1
  code=$?
  end=$(date +%s.%N)
  echo "[$label] $*: exit $code in $(awk -v a="$start" -v b="$end" 'BEGIN { printf "%.2f", b - a }') s"
  n=3
  [ "$code" -eq 0 ] || { n=30; bad=1; }
  tail -n "$n" /tmp/out.txt | sed 's/^/    /'
}
echo "as: $(id -un) (uid $(id -u)), machine $(uname -m)"
echo "toolchain folders: $(ls "${RUSTUP_HOME:-/nonexistent}/toolchains" 2>&1 | tr '\n' ' ')"
echo "cc: $(cc --version 2>&1 | head -n 1)"
in_tmp=$(ls -A /tmp 2>&1 | tr '\n' ' ')
echo "in /tmp before the copy: ${in_tmp:-nothing}"
[ ! -e /tmp/rs ] || { echo "probe: /tmp/rs exists before the copy, so the first build would not be cold"; exit 9; }
cp -R /src/tools/rs /tmp/rs && cd /tmp/rs || { echo "probe: cannot copy the sources to /tmp/rs"; exit 9; }
for d in target .cargo-home bin; do
  [ ! -e "$d" ] || { echo "probe: the copy holds $d before the first build, so that build would not be cold"; exit 9; }
done
run "build, cold" ./build.sh build
run "build, warm" ./build.sh build
run test ./build.sh test
run clippy ./build.sh clippy
run fmt ./build.sh fmt
run "the program" ./bin/guard version
run "the program" ./bin/guard build
msg=$(curl -sS -m 5 -o /dev/null https://static.crates.io/ 2>&1)
code=$?
msg=$(printf '%s\n' "$msg" | head -n 1)
case $code in
  0) what="REACHED, so the container has a network" ;;
  127) what="not tried: the image has no curl" ;;
  *) what="not reached" ;;
esac
echo "a crate registry from inside (https://static.crates.io/): $what; curl exit $code${msg:+: $msg}"
exit $bad
"""


class StepFailed(Exception):
    """A step on the host failed; the message names the step."""


def host(step: str, argv: list[str], data: bytes = b"") -> bytes:
    """Runs one command on the host and returns its standard output; any failure raises StepFailed naming the step."""
    try:
        r = subprocess.run(argv, input=data, capture_output=True)
    except OSError as exc:
        raise StepFailed(f"{step}: cannot run {argv[0]}: {exc}") from None
    if r.returncode != 0:
        why = r.stderr.decode(errors="replace").strip().splitlines()
        raise StepFailed(f"{step} failed (exit {r.returncode}): {why[-1] if why else 'no message'}")
    return r.stdout


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0].startswith("-"):
        sys.stderr.write(__doc__ or "")
        return 2
    image, repo = argv
    try:
        try:
            with open(__file__, "rb") as fh:
                script_sha = hashlib.sha256(fh.read()).hexdigest()
        except OSError as exc:
            raise StepFailed(f"reading this script: {exc}") from None
        inspect = ["docker", "image", "inspect", "--format", "{{.Id}}", image]
        image_id = host("docker image inspect", inspect).decode(errors="replace").strip()
        if not image_id:
            raise StepFailed(f"docker image inspect named no id for {image}")
        rev = ["git", "-C", repo, "rev-parse", "--verify", "HEAD^{commit}"]
        commit = host("git rev-parse", rev).decode(errors="replace").strip()
        tar = host("git archive", ["git", "-C", repo, "archive", "--format=tar", commit, "tools/rs"])
        try:
            src = tempfile.mkdtemp(prefix="box-probe-d-")
        except OSError as exc:
            raise StepFailed(f"making the export folder: {exc}") from None
        sys.stderr.write(f"probe (d): tools/rs of {commit[:12]} is exported to {src}, which stays\n")
        host("tar", ["tar", "-x", "-f", "-", "-C", src], tar)
    except StepFailed as exc:
        sys.stderr.write(f"probe (d): {exc}\n")
        return 1
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    print(f"probe (d) for the box, run {now}")
    print(f"script: probe-d.py, sha256 {script_sha}")
    print(f"image: {image}, id {image_id}")
    print(f"sources: tools/rs at commit {commit} (git archive), mounted read-only at /src")
    sys.stdout.flush()
    argv = ["docker", "run", "--rm", "--network", "none", "--user", "1000:1000", "--entrypoint", "timeout",
            "--security-opt", "no-new-privileges", "--cap-drop", "ALL", "--pids-limit", "512", "-e", "HOME=/tmp",
            "--mount", f"type=bind,src={src},dst=/src,readonly", image, "-k", "10", "600", "sh", "-c", INSIDE]
    try:
        code = subprocess.run(argv, stdin=subprocess.DEVNULL).returncode
    except OSError as exc:
        print(f"probe (d): docker run: cannot run docker: {exc}")
        return 1
    if code in (0, 1):
        print(f"probe (d): exit {code}, {'every verb exited 0' if code == 0 else 'a verb failed (above)'}")
        return code
    print(f"probe (d): docker run ended with exit {code}, so the probe did not finish its steps; exit 1")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

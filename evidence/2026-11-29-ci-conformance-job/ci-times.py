"""Print the times of the CI jobs `test` and `conformance` for each attempt of one run of the workflow `ci`, and the
time of each job's pytest step, as the GitHub API gives them (item #118, criterion 3). With `recent N`, the pytest
step of the `test` jobs in the last N runs of `ci` on any branch, to show how much one step varies. Read-only; needs
`gh`.
usage: python3 ci-times.py <owner/repo> <run id> <attempt> [<attempt> ...]
       python3 ci-times.py <owner/repo> recent <N>
    python3 ci-times.py kacper38/agent-change-control 46394376822 1 2 3 > ci-times-f0f5e03.txt
"""
import datetime
import hashlib
import json
import pathlib
import subprocess
import sys


def api(path):
    out = subprocess.run(["gh", "api", path], check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def seconds(a, b):
    f = lambda x: datetime.datetime.strptime(x, "%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    return int((f(b) - f(a)).total_seconds())


def mmss(s):
    return f"{s // 60}m{s % 60:02d}s"


def main(repo, run_id, attempts):
    me = pathlib.Path(__file__).read_bytes()
    print(f"ci-times.py sha256 {hashlib.sha256(me).hexdigest()}")
    run = api(f"repos/{repo}/actions/runs/{run_id}")
    print(f"run {run_id} of {run['name']}, head {run['head_sha']}, event {run['event']}, branch {run['head_branch']}")
    for n in attempts:
        jobs = api(f"repos/{repo}/actions/runs/{run_id}/attempts/{n}/jobs?per_page=100")["jobs"]
        print(f"\nattempt {n}")
        for job in sorted(jobs, key=lambda j: j["name"]):
            if not job["name"].startswith(("test", "conformance", "ci")):
                continue
            took = mmss(seconds(job["started_at"], job["completed_at"]))
            line = f"  {job['name']:26} {job['conclusion']:8} job {took}"
            for step in job.get("steps", []):
                if step["name"].startswith("Run python -m pytest"):
                    line += f", pytest step {mmss(seconds(step['started_at'], step['completed_at']))}"
            print(line)


def recent(repo, n):
    print(f"ci-times.py sha256 {hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}")
    print(f"the pytest step of the test jobs in the last {n} runs of ci that have finished, newest first")
    runs = api(f"repos/{repo}/actions/workflows/ci.yml/runs?status=completed&per_page={n}")["workflow_runs"]
    for run in runs:
        jobs = api(f"repos/{repo}/actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100")["jobs"]
        for job in sorted(jobs, key=lambda j: j["name"]):
            for step in job.get("steps", []) if job["name"].startswith("test") else []:
                if step["name"].startswith("Run python -m pytest") and step.get("completed_at"):
                    took = mmss(seconds(step["started_at"], step["completed_at"]))
                    print(f"  run {run['id']} attempt {run['run_attempt']} {run['head_sha'][:7]} {run['created_at']}"
                          f"  {job['name']:18} {took}  {step['name'][len('Run '):]}")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[2] == "recent":
        recent(sys.argv[1], int(sys.argv[3]))
    elif len(sys.argv) >= 4:
        main(sys.argv[1], sys.argv[2], sys.argv[3:])
    else:
        sys.exit("usage: ci-times.py <owner/repo> <run id> <attempt> [<attempt> ...] | <owner/repo> recent <N>")

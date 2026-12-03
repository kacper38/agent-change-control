#!/bin/bash
# P #112: one install into a fresh target (plan row 2.5, the issue's fourth criterion), plus ci.yml's two
# installer steps. Usage: fresh-target.sh KIT_DIR WORK_DIR   (WORK_DIR must not exist)
set -u
KIT="$1"; W="$2"
[[ -e "$W" ]] && { echo "work dir exists: $W" >&2; exit 2; }
mkdir -p "$W"
T="$W/target"
cd "$KIT" || exit 2
echo "## kit: $(git rev-parse HEAD) ($(git log -1 --format=%s))"
echo "## date: $(date -u +%Y-%m-%dT%H:%M:%SZ)"

echo; echo "## 1. ci.yml 'installer is idempotent' (target folder without git)"
bash -n install.sh && echo "bash -n: ok"
mkdir -p "$W/kit-target"
./install.sh --into "$W/kit-target" | sed "s#$W#<W>#g"
./install.sh --into "$W/kit-target" | sed "s#$W#<W>#g" | tee "$W/second-ci.txt"
grep -q 'changes: 0 ' "$W/second-ci.txt" && echo "second run: changes: 0 -> ok" || echo "second run: FAIL"
test -f "$W/kit-target/.claude/kit-version" && echo "kit-version: present"

echo; echo "## 2. a new git init folder: two installs"
git init -q "$T"
./install.sh --into "$T" | sed "s#$W#<W>#g"
./install.sh --into "$T" | sed "s#$W#<W>#g" | tee "$W/second.txt"
grep -q 'changes: 0 ' "$W/second.txt" && echo "second run: changes: 0 -> ok" || echo "second run: FAIL"
echo "core.hooksPath: $(git -C "$T" config --get core.hooksPath)"
echo "guard.json boundary: $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["boundary"])' "$T/.claude/guard.json")"
echo "guard.json keys: $(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))))' "$T/.claude/guard.json")"
for rel in tools/identity/app_token.py tools/guard/decision_line.py tools/guard/approval_check.py \
           .github/workflows/agent-approval-check.yml .github/rulesets/main.json; do
  cmp -s "$KIT/$rel" "$T/$rel" && echo "installed, same bytes: $rel" || echo "MISSING or different: $rel"
done
[[ -e "$T/tools/identity/probe.py" ]] && echo "probe.py: installed (unexpected)" || echo "probe.py: not installed"

echo; echo "## 3. each installed Python file compiles on 3.9 and 3.13"
cd "$T" || exit 2
git ls-files -o --exclude-standard | grep '\.py$' | sort > "$W/pyfiles.txt"
echo "python files: $(wc -l < "$W/pyfiles.txt" | tr -d ' ')"
for v in 3.9 3.13; do
  uv run --offline --no-project --python "$v" python -c '
import sys
bad = []
for f in open(sys.argv[1]).read().split():
    try:
        compile(open(f, encoding="utf-8").read(), f, "exec")
    except SyntaxError as e:
        bad.append(f"{f}: {e}")
print(sys.version.split()[0], "compiled", "ok" if not bad else bad)' "$W/pyfiles.txt"
done

echo; echo "## 4. the installed guard (hook pre, Claude Code form), cwd and CLAUDE_PROJECT_DIR = the target"
hook() {
  local cmd="$1" payload
  payload="$(python3 -c 'import json,sys; print(json.dumps({"session_id":"p112","hook_event_name":"PreToolUse",
"tool_name":"Bash","tool_input":{"command":sys.argv[1]},"cwd":sys.argv[2]}))' "$cmd" "$T")"
  local out code
  out="$(printf '%s' "$payload" | CLAUDE_PROJECT_DIR="$T" KZ_TELEMETRY_DIR="$W/telemetry" python3 tools/guard/guard.py hook pre --wrapper claude 2>/dev/null)"; code=$?
  local verdict
  verdict="$(printf '%s' "$out" | python3 -c 'import json,sys
t=sys.stdin.read().strip()
o=json.loads(t).get("hookSpecificOutput",{}) if t else {}
print(o.get("permissionDecision","?") + " [" + " ".join(o.get("permissionDecisionReason","").split())[:150] + "]" if t else "silent")' 2>/dev/null || echo unreadable)"
  printf '%-62s -> %s (exit %s)\n' "$cmd" "$verdict" "$code"
}
echo "branch: $(git branch --show-current)"
hook "git push --force origin main"
hook "git commit -m y"
git switch -q -c feat/x && echo "branch: $(git branch --show-current)"
hook "git commit -m y"
hook "git push origin feat/x"
hook "git push --force origin feat/x"
hook "git -c user.name=x commit -m y"
hook "gh pr review 3 --approve"
hook "env -u GH_TOKEN gh pr list"
hook "gh pr merge 3 --match-head-commit 0123456789abcdef0123456789abcdef01234567"

echo; echo "## 5. without identity the checks report not configured (no forge call before that point)"
python3 tools/guard/decision_line.py --repo owner/repo --pr 1 --root .; echo "exit $?"
python3 tools/guard/approval_check.py --repo owner/repo --pr 1 --root .; echo "exit $?"

echo; echo "## 6. without app the SessionStart hook writes nothing"
: > "$W/env-file"
CLAUDE_ENV_FILE="$W/env-file" CLAUDE_PROJECT_DIR="$T" python3 tools/identity/app_token.py session-env; echo "exit $?"
echo "env file bytes: $(wc -c < "$W/env-file" | tr -d ' ')"

echo; echo "## 7. ci.yml 'installer sets core.hooksPath only when unset'"
cd "$KIT" || exit 2
git init -q "$W/kit-git" && ./install.sh --into "$W/kit-git" >/dev/null
[ "$(git -C "$W/kit-git" config --get core.hooksPath)" = ".githooks" ] && echo "unset -> .githooks: ok"
git init -q "$W/kit-husky" && git -C "$W/kit-husky" config core.hooksPath .husky
./install.sh --into "$W/kit-husky" > "$W/husky.txt"
[ "$(git -C "$W/kit-husky" config --get core.hooksPath)" = ".husky" ] && echo "husky kept: ok"

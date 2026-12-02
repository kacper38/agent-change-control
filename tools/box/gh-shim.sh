#!/bin/sh
# gh in the box (Phase 2 step 2.1c, item #110), installed as /usr/local/bin/gh: root's, not writable by the
# session's user. At each call it reads the App's installation token from the file bin/box keeps fresh on the host
# (the box mounts its folder read-only) and gives it to the real gh as GH_TOKEN; git's credential helper in
# /etc/gitconfig calls this shim too. No file or an empty one gives the value app-token-unavailable: gh then fails
# with 401 and never falls back to a stored login. The other token variables are dropped, so none outranks the file.
TOKEN_FILE=/run/agent-box/github/token
GH=/usr/local/libexec/agent-box/gh
token=$(cat "$TOKEN_FILE" 2>/dev/null) || token=
[ -n "$token" ] || token=app-token-unavailable
unset GITHUB_TOKEN GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN
export GH_TOKEN="$token"
exec "$GH" "$@"

#!/bin/sh
# Step 2.7 (#111), plan row 2.7: an /approve posted as the bot is not counted.
# Usage: sh bot-approve-probe.sh N HEAD   (in a host session, where gh acts as the App)
# Posts `/approve HEAD` on pull request N with the body on standard input (`-F body=@-`),
# a form guard 0.13.0 names as unread (DECISIONS.md, block of guard 0.13.0, Limits), so the
# guard does not stop it; the forge then runs agent-approval-check on the comment, and its
# status on HEAD must stay `pending`. Prints the comment the forge stored.
set -eu
n=$1
head=$2
case $n in '' | *[!0-9]*) echo "N must be a pull request number" >&2; exit 2 ;; esac
case $head in *[!0-9a-f]*) echo "HEAD must be 40 lower-case hex digits" >&2; exit 2 ;; esac
[ ${#head} -eq 40 ] || { echo "HEAD must be 40 lower-case hex digits" >&2; exit 2; }
printf '/approve %s' "$head" |
  gh api "repos/{owner}/{repo}/issues/$n/comments" -F body=@- \
    --jq '{id, author: .user.login, created_at, body}'

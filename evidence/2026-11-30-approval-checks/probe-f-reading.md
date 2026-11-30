# Probe (f), a first reading: `anthropics/claude-code-action/agent-approval-check`

Status: **read, not verified.** A cloud session cannot read another repository through `gh`, so a fetch agent read
the public pages on 2026-11-30 and reported what follows. The agent got the first 40,000 of the script's 67,000
characters word for word and a summary of the rest. Nothing was run. The worker of item #107 reads the source
again at the pin on the host and corrects this file's claims in its first commit; until then no line here is a
fact of the action.

Pages read: the folder listing, `action.yml`, `README.md`, `agent_approval_check.py` and the folder's commit list,
all on the branch `main` of the action's repository.

| Question of plan section 1, probe (f) | What the agent reported | What follows for the plan |
|---|---|---|
| The pin | The newest commit that touched the folder is `846d5d8993b09aeea48c5cdde44b7c68f0ba24bc` ("Commits on Jun 30, 2026"); one commit is listed | The plan read `9fa68854da5f` on 2026-11-15. The two do not agree and neither was checked here: `9fa6…` may be the repository's head that day. The worker settles which full SHA is pinned |
| Inputs | `required_approvals` (default 2), `agent_emails`, `agent_logins`, `excluded_approvers`, `exempt_head_branches`, `exempt_path_prefixes`, `protected_bases`, `config_file`, `docs_url`, `github_token` | `required_approvals: 1` must be set; the identities go in as `agent_emails` and `agent_logins` |
| The status | A commit status, context `agent-approval-check`, `success` or `pending`, never `failure`, on the pull request's head as GraphQL `headRefOid` names it. Also one comment on the pull request that it keeps up to date | The comment needs `pull-requests: write`; the plan's workflow grants statuses only |
| `workflow_run` | The script takes the first entry of `workflow_run.pull_requests`, and ends with no status when the list is empty. The README and `action.yml` do not name the event; the README's example starts on `pull_request_target` | Served by the code, not documented. `pull_request_target` is ruled out by the owner's decision 3 |
| A review counts only for its own head | No. The script does not compare a review's commit with the head; it leaves stale reviews to the repository's "dismiss stale approvals" setting | Depends on probe (h), which is open; until then he approves by comment only, as the plan says |
| An `/approve` comment | First line only, `/approve` and 12 to 40 hex characters, compared as a prefix of the head | The plan and step 2.0 count 40 characters only; the action would accept 12 |
| An edited comment | No edit time is read; the comment's text as it stands is judged | **An edited comment counts.** Plan section 6, line 9 names this as a case in which the own script replaces the action |
| Authors, committers, opener | The committer's address and the opener's login are read. A commit's author is not. An approving review by an agent login also marks the pull request | The plan's row 2.2 wants author, committer and opener. Authors are missing |
| Who may approve | An owner, member or collaborator with write access; agent logins never; the pull request's author counts once, through `/approve` | Matches step 2.0, apart from the 12 characters and the edit |
| Named limits | More than 100 commits count as agent work; a second open pull request with the same head holds the status at `pending`; whoever can push a workflow to the default branch can post any status | The last one is the limit plan section 12 already names |

## What this means, if the worker confirms it

Two of the three conditions of plan section 6, line 9 would hold: an edited comment counts, and authors are not
read. Then the plan's own rule replaces the action with a script of this repository, of about 150 lines of standard
library. The brief beside this file asks for the confirmation first and names both ways.

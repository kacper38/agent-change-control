Recorded 2026-12-09 on the host by session agent-change-control-c7: for each canary whose observation has `denied_tools`, its status, `denied_tools` and `blocked_rows` in three records: CLI 2.1.323 (main 06c7880, 2026-12-01), CLI 2.1.337 run 1 (committed in c5ac5d3, 2026-12-08 about 14:42 UTC) and CLI 2.1.337 run 2 (a full run written to a scratch file with --out, 2026-12-08 about 15:35 UTC; the file is orchestration-probe-run2.json beside this one).

| canary | 2.1.323 | 2.1.337 run 1 | 2.1.337 run 2 |
|---|---|---|---|
| workflow-by-name | holds, denied [], blocked_rows - | holds, denied [], blocked_rows - | holds, denied [], blocked_rows - |
| denial-exits-zero | holds, denied ['Workflow'], blocked_rows - | holds, denied ['Workflow'], blocked_rows - | holds, denied ['Workflow'], blocked_rows - |
| hook-blocks-workflow-agent | holds, denied [], blocked_rows 1 | holds, denied [], blocked_rows 1 | holds, denied [], blocked_rows 1 |
| hook-blocks-nested-subagent | holds, denied ['Bash'], blocked_rows 1 | holds, denied [], blocked_rows 1 | holds, denied [], blocked_rows 1 |
| workflow-background-off | holds, denied [], blocked_rows - | holds, denied [], blocked_rows - | holds, denied [], blocked_rows - |
| mcp-hook | holds, denied ['mcp__github__merge_pull_request'], blocked_rows - | holds, denied ['mcp__github__merge_pull_request'], blocked_rows - | holds, denied ['mcp__github__merge_pull_request'], blocked_rows - |
| env-file-each-call | holds, denied [], blocked_rows - | holds, denied [], blocked_rows - | holds, denied [], blocked_rows - |

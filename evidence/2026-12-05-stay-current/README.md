# One real read of `stay_current.py run` (item #143)

No write: run without `--post`, in the box, as the App's installation token (not the job's token: what that token
reads is known after the first run of the workflow). No upstream text is in this file; only places, sizes, sha256
sums, versions and counts.

- Command: `python3 tools/orchestration/stay_current.py run`, in the clone at the branch `feat/stay-current`
- Time: 2026-12-05, started 20:58:56 UTC, ended 20:59:02 UTC
- Exit code: 0
- Body: 60,084 bytes (at most 60,000 characters); fingerprint `03d431683dbb`

## Claude Code

- Place: `anthropics/claude-code` `CHANGELOG.md`, read raw through `gh api`: HTTP 200
- Size 1,559,661 bytes, sha256 `8d211509260a355b413182395a63d0abab452730c537a859fa891578709ee08a`
- From 2.1.323 (`cli_version` of `tools/orchestration/verified.json`) to 2.1.337
- 397 of 2,358 entries match: subagent 79, workflow 22, hook 125, bare 8, permission 153, sandbox 41 (an entry with
  two keywords counts under each)
- The entry of 2.1.332 that finding 3 of plan rev 4 quotes (the `PreSkillShellCommand` hook event) is in the list,
  under `hook`, and among the rows the cut body shows
- The body shows 205 of these rows; 192 are left out by the cut at 60,000 characters, which keeps the same number
  of rows per source

## VS Code

- Place: `microsoft/vscode-docs` `release-notes`, the listing: HTTP 200, 137,333 bytes, sha256
  `948c408d21e69324eb9134bf911a7d4f250945cb38ad1169abf77cece21f1862`
- From 1.141 (`watch.json`) to 1.150: 9 releases read, 100 lines match: subagent 2, workflow 18, hook 8,
  permission 55, sandbox 33; 1.150 has no matching line; all 100 rows are shown

| File | Bytes | sha256 |
|---|---|---|
| `release-notes/v1_142.md` | 26,863 | `f01d158c28d22038c1781b4f5389a208e2d146d224ed67f6db931aafce2fbe7e` |
| `release-notes/v1_143.md` | 38,042 | `e8f8dce1d49606bcf6aac6cc2e6c3e499f1c5ead4c04ed78f2f3083320e5adb3` |
| `release-notes/v1_144.md` | 51,062 | `8d12287c0ad40534baa08731d732e74bfedb4170f0890370fc3b7b79bf642ce5` |
| `release-notes/v1_145.md` | 35,592 | `67c285da57c13a714a55dbee614e86357b6745be06a64a79b6456e60378b2863` |
| `release-notes/v1_146.md` | 31,829 | `3e4ce1e1e9e07bec2cd7e57db46e1c5bcc5904fc8151776b65ff424ed12e8c07` |
| `release-notes/v1_147.md` | 41,164 | `9bd6a885800882da154c5d96f46f4e30a0c4cb157e95122f91598684ffb08948` |
| `release-notes/v1_148.md` | 20,990 | `68223ccd68ea2a318fd1a2d07cc9979bc6ff76f1091220d359e7cf1bd0a19dbb` |
| `release-notes/v1_149.md` | 25,053 | `d9a43b652c7facd005237de0f0f9fe7e078eb203bee0464490170bc5e936bea0` |
| `release-notes/v1_150.md` | 3,413 | `9a98ab861c9e97d0ab62a42fe1dde162378b9fc5733705d42a903839b149c0f7` |

## Ruleset

As printed, no FAIL and no GAP:

```text
- NOT READ bypass_actors: the job's token reads it as null; `python3 tools/orchestration/assert_run.py ruleset` under the owner's login reads it
- NOT READ the default workflow token: the job's token may not read its endpoint; `python3 tools/orchestration/assert_run.py ruleset` under the owner's login reads it
```

The two lines name what the App's token could not read here; the rules themselves equal the file on origin's main.

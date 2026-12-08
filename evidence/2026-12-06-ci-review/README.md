# Item #147: the review in CI, probes and runs of 2026-12-06

Session g147 (Claude Opus 5.5, in the box), branch `feat/ci-review` from `main` at `2a485d36f1b7`. Each read is
`gh api --method GET` with the box's App token; its body stayed in `/tmp` and is named by status, bytes and sha256.
These runs are evidence for the report, not checks of the pull request.

## 1. GitHub's agentic workflows: `github/gh-aw`, default branch `main` at `85c497105b4bac03451c5854d1ceb3000af10692`

| Read (`?ref=` that commit) | Status | Bytes | sha256 of the body |
|---|---|---|---|
| `repos/github/gh-aw` | 200 | 6361 | `7497b6471ce6b861e92a346e9c5090c1c0eb8f4f3b219060be41820a43c74324` |
| `commits/main` | 200 | 373019 | `9443956cc4515c855d77270c855b1b16d65df3febeb083b431cd727aaf8c1898` |
| `git/trees/<commit>?recursive=1` (14,199 entries) | 200 | 3527843 | `61747c4c1c934d74d60b04bad90ef5bf58ee5eaf56bde88167d9e5fdcefd960d` |
| `docs/src/content/docs/introduction/architecture.mdx` (blob `3235a520`) | 200 | 58770 | `c7462b94ccd8a0e70af09a9f89ee79a816102cd4e33cd2b4a0a7719e22b07b43` |
| `docs/src/content/docs/reference/safe-outputs.md` (blob `878704b5`) | 200 | 240124 | `61fb04d963d2693100964235ad74762455d80fbf1be94733ae0762c332543fcf` |
| `docs/src/content/docs/engines/claude.md` (blob `b7512473`) | 200 | 3690 | `e93de314c29601acd7a1255fa4e6283013ae812b38913a088b59b52691118477` |
| `docs/src/content/docs/reference/engines/claude.md` (blob `3a77094f`) | 200 | 14410 | `f66f06d721701a0274406d36f7b5a472ba4cf332cd8fb5112cb363f2c9aea2e3` |
| `.github/workflows/smoke-claude.lock.yml` (blob `800878c9`, 3,779 lines) | 200 | 364342 | `b349552e0ee0f609f832d753e4cce9aa8e6588152787d763523b21cf0a180935` |

Answers, from the compiled workflow the project runs itself with the Claude engine (`smoke-claude.lock.yml`):
1. The agent job holds no write permission: lines 659-664, all `read`.
2. `safe_outputs` applies the output (lines 3489-3502): after `detection` succeeded, with `checks`, `issues`,
   `pull-requests` and `security-events` write; a `max` per output kind (line 411).
3. A label: `pull_request` `labeled` (lines 80-84), its name in `pre_activation`'s `if:` (lines 3419-3423), a same-repo
   head (line 3420) and the actor's role (line 3478); that event runs the pull request's copy (GitHub's rule).
4. The credential: the secret `ANTHROPIC_API_KEY` (line 1995) or federation; no subscription token (`engines/claude.md`
   line 6, `reference/engines/claude.md` line 10).
5. Adopting: the `gh aw compile` compiler (`architecture.mdx` line 501), a generated file of 263,641 bytes, every
   `uses:` at a full SHA and every container by digest (line 2).
6. The text reaches the agent as the activation job's sanitized output (line 163; `architecture.mdx` line 93).

```text
engines/claude.md:6            Run Claude Code on GitHub events using an Anthropic API key or GitHub Copilot inference. A Claude subscription OAuth login is not supported.
architecture.mdx:145           The SafeOutputs subsystem enforces permission isolation by ensuring that agent execution never has direct write access to external state.
smoke-claude.lock.yml:84             - labeled
smoke-claude.lock.yml:664            pull-requests: read # Read pull requests and review comments for workflow context.
smoke-claude.lock.yml:3478           GH_AW_REQUIRED_ROLES: "admin,maintainer,write"
smoke-claude.lock.yml:3501           pull-requests: write # Create or update pull requests and review comments.
```

Built: the hand-written workflow (`DECISIONS.md`, item #147, first line).

## 2. The actions

| Read | Status | Bytes | sha256 of the body |
|---|---|---|---|
| `anthropics/claude-code-action` `action.yml` at `61a9c274…` (blob `cf636eb1`) | 200 | 33683 | `0bb8fb5989d88b7971b6aed359542ef9ddcde7012ca636f6eaf86e8378a02e6f` |
| the same, `base-action/action.yml` (blob `8ead17fe`) | 200 | 17693 | `d14d18447910487e200d0510b7b0f3fd8f4130eda3e3c9dd3c6535d661e4142c` |
| `actions/upload-artifact` `releases/latest` → `v7.0.2` | 200 | 2376 | `1cd4b7da146610d5396bc37b83b7bf1ed46e0bbedfec232cd330e9d238baa05a` |
| `commits/v7.0.2` → `cf430e030ddbb5b0abf93d22962f4752f3646cd9` | 200 | 6550 | `201956970e8672a739d608ad23c65564334769aa983452461c053713d33effd3` |
| its `action.yml` at that commit (blob `7cb4d1e8`) | 200 | 5956 | `e1b38504efa4c5f2a4b061500b3a2aad9947b621b1cefdcc9ff43205b5b45249` |

`base-action/action.yml`: `prompt_file` (lines 13-16), `settings` as JSON or a path (17-20), `claude_args`,
`claude_code_oauth_token` (33-36), the output `execution_file` (99-101), no GitHub token input; `id-token` only for
federation (`action.yml` line 74). Form A is built. Upload: `if-no-files-found` (lines 11-19, default `warn`) and
`retention-days` (20-25, 1 to 90).

## 3. A real `decide`, on open pull request #165

```text
$ env PR_NUMBER=165 EVENT_HEAD= GITHUB_REPOSITORY=kacper38/agent-change-control GITHUB_REPOSITORY_OWNER=kacper38 \
    GITHUB_OUTPUT=/tmp/g147/gh_output python3 /work/tools/review/ci_review.py decide
ci-review: no review: no label claude-review on it now
$ cat /tmp/g147/gh_output
review=no
```

Exit 0, as expected: the label does not exist yet.

## 4. The screen on the last 30 merges on `main`

For each of `git rev-list --merges --first-parent -n 30 origin/main`: `fresh_review.diff_text(<merge>^1, <merge>^2)`,
screened by `egress_screen.screen_text`, target `claude`, the kit's config with the boundary `client` (a script in
`/tmp`, not committed). 24 sent, 6 held, all 6 for size over 200,000 bytes (262,725 to 27,778,283), one of them also
for `secret:openai-anthropic-key` (`c179b45de4cd`, vendored crates: the `sk-` match inside a word). No other pattern.

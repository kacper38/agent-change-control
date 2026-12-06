# Item #147: the review in CI, probes and runs of 2026-12-06

Session g147 (Claude Opus 5.5, in the box), on the branch `feat/ci-review` from `main` at
`2a485d36f1b73f1de026be16d72ab26b1ff2f49a`. Every read below is `gh api --method GET` with the box's App token; each
answer's body was kept in `/tmp` (not committed) and is named here by HTTP status, size in bytes and sha256 of the body.
These runs are evidence for the report, not checks of the pull request.

## 1. GitHub's agentic workflows (`github/gh-aw`)

| Read | Status | Bytes | sha256 of the body |
|---|---|---|---|
| `repos/github/gh-aw` (default branch: `main`) | 200 | 6361 | `7497b6471ce6b861e92a346e9c5090c1c0eb8f4f3b219060be41820a43c74324` |
| `repos/github/gh-aw/commits/main` → `85c497105b4bac03451c5854d1ceb3000af10692` | 200 | 373019 | `9443956cc4515c855d77270c855b1b16d65df3febeb083b431cd727aaf8c1898` |
| `git/trees/85c49710…?recursive=1` (14,199 entries, not truncated) | 200 | 3527843 | `61747c4c1c934d74d60b04bad90ef5bf58ee5eaf56bde88167d9e5fdcefd960d` |
| `contents/docs/src/content/docs/introduction/architecture.mdx?ref=85c49710…` (blob `3235a520`, 855 lines) | 200 | 58770 | `c7462b94ccd8a0e70af09a9f89ee79a816102cd4e33cd2b4a0a7719e22b07b43` |
| `contents/docs/src/content/docs/reference/safe-outputs.md?ref=85c49710…` (blob `878704b5`, 2,676 lines) | 200 | 240124 | `61fb04d963d2693100964235ad74762455d80fbf1be94733ae0762c332543fcf` |
| `contents/docs/src/content/docs/engines/claude.md?ref=85c49710…` (blob `b7512473`, 52 lines) | 200 | 3690 | `e93de314c29601acd7a1255fa4e6283013ae812b38913a088b59b52691118477` |
| `contents/docs/src/content/docs/reference/engines/claude.md?ref=85c49710…` (blob `3a77094f`, 100 lines) | 200 | 14410 | `f66f06d721701a0274406d36f7b5a472ba4cf332cd8fb5112cb363f2c9aea2e3` |
| `contents/.github/workflows/smoke-claude.lock.yml?ref=85c49710…` (blob `800878c9`, 3,779 lines, 263,641 bytes) | 200 | 364342 | `b349552e0ee0f609f832d753e4cce9aa8e6588152787d763523b21cf0a180935` |
| `contents/.github/workflows/security-review.lock.yml?ref=85c49710…` (blob `b3a0f0cb`, Copilot engine, not used for the answers) | 200 | 287239 | `95d22b670328ff050d35a8b9ad569ac26b8e5a2bab7beb7a6cfe7bbe044f88b1` |
| `contents/.github/workflows/security-review.md?ref=85c49710…` (blob `84728b1c`) | 200 | 13305 | `8ae1a1a6c69f9038950be195406224ea6b88fdc6b2370540f61f5998e0490e05` |

The compiled workflow read is `smoke-claude.lock.yml`, one the project runs itself with the Claude engine.

1. Does the agent job hold a write permission? No. `smoke-claude.lock.yml` lines 659-664, job `agent`: `actions`,
   `contents`, `discussions`, `issues`, `pull-requests`, each `read`.
2. Which job applies the output? `safe_outputs` (lines 3489-3502), after `activation`, `agent` and `detection`, only
   when `needs.detection.result == 'success'`, with `checks`, `issues`, `pull-requests` and `security-events` write;
   limits per output kind in the prompt's tool list (line 411, `add_comment(max:2)` and others).
3. How does a label start it, from whose copy? `on: pull_request: types: [labeled]` (lines 80-84), the label's name in
   the `if:` of `pre_activation` (lines 3419-3423), a role check of the actor (`GH_AW_REQUIRED_ROLES: "admin,maintainer,write"`,
   line 3478) and a head in the same repository (line 3420). The `pull_request` event runs the file as the pull
   request's merge commit has it, so the pull request's own copy (GitHub's rule, not read from these files).
4. The model credential: the secret `ANTHROPIC_API_KEY` given to the agent's step (line 1995), or workload identity
   federation; a subscription token is not taken: `engines/claude.md` line 6 and `reference/engines/claude.md` line 10.
5. Adopting: the `gh aw compile` compiler (`architecture.mdx` line 501), a generated file of 3,779 lines for one
   workflow, every `uses:` at a full SHA and every container by digest (the manifest on line 2).
6. The pull request's text reaches the model as the activation job's sanitized output (line 163,
   `text: ${{ steps.sanitized.outputs.text }}`; "Activation / Content Sanitization" in `architecture.mdx` line 93).

Quoted upstream lines (at most ten):

```text
engines/claude.md:6            Run Claude Code on GitHub events using an Anthropic API key or GitHub Copilot inference. A Claude subscription OAuth login is not supported.
reference/engines/claude.md:10 ... Subscription OAuth tokens are unsupported.
architecture.mdx:145           The SafeOutputs subsystem enforces permission isolation by ensuring that agent execution never has direct write access to external state.
smoke-claude.lock.yml:84             - labeled
smoke-claude.lock.yml:664            pull-requests: read # Read pull requests and review comments for workflow context.
smoke-claude.lock.yml:3478           GH_AW_REQUIRED_ROLES: "admin,maintainer,write"
smoke-claude.lock.yml:3501           pull-requests: write # Create or update pull requests and review comments.
```

Built: the hand-written workflow (decision 3 of the brief; `DECISIONS.md`, item #147).

## 2. The model action at `61a9c274fa7110a66dfafc1bbbced03833eb25fe` (v1.0.269)

| Read | Status | Bytes | sha256 of the body |
|---|---|---|---|
| `repos/anthropics/claude-code-action/contents/action.yml?ref=61a9c274…` (blob `cf636eb1`, 459 lines) | 200 | 33683 | `0bb8fb5989d88b7971b6aed359542ef9ddcde7012ca636f6eaf86e8378a02e6f` |
| `…/contents/base-action/action.yml?ref=61a9c274…` (blob `8ead17fe`, 245 lines) | 200 | 17693 | `d14d18447910487e200d0510b7b0f3fd8f4130eda3e3c9dd3c6535d661e4142c` |

`base-action/action.yml`: inputs `prompt`, `prompt_file` ("Path to a file containing the prompt", lines 13-16),
`settings` ("Claude Code settings as JSON string or path to settings JSON file", lines 17-20), `claude_args`,
`claude_code_oauth_token` (lines 33-36); output `execution_file` (lines 99-101); no GitHub token input; `id-token` only
for workload identity federation (`anthropic_federation_rule_id`, described in `action.yml` line 74). Form A is built:
the base action with `prompt_file`, no tool.

## 3. `actions/upload-artifact`

| Read | Status | Bytes | sha256 of the body |
|---|---|---|---|
| `repos/actions/upload-artifact/releases/latest` → tag `v7.0.2` | 200 | 2376 | `1cd4b7da146610d5396bc37b83b7bf1ed46e0bbedfec232cd330e9d238baa05a` |
| `repos/actions/upload-artifact/commits/v7.0.2` → `cf430e030ddbb5b0abf93d22962f4752f3646cd9` | 200 | 6550 | `201956970e8672a739d608ad23c65564334769aa983452461c053713d33effd3` |
| `…/contents/action.yml?ref=cf430e03…` (blob `7cb4d1e8`, 75 lines) | 200 | 5956 | `e1b38504efa4c5f2a4b061500b3a2aad9947b621b1cefdcc9ff43205b5b45249` |

`if-no-files-found` (lines 11-19: `warn`, `error`, `ignore`; default `warn`) and `retention-days` (lines 20-25: 1 to 90
unless the repository's setting changes it).

## 4. A real `decide`

On open pull request #165, with the box's token and `GITHUB_OUTPUT` in `/tmp`:

```text
$ env PR_NUMBER=165 EVENT_HEAD= GITHUB_REPOSITORY=kacper38/agent-change-control GITHUB_REPOSITORY_OWNER=kacper38 \
    GITHUB_OUTPUT=/tmp/g147/gh_output python3 /work/tools/review/ci_review.py decide
ci-review: no review: no label claude-review on it now
exit 0
$ cat /tmp/g147/gh_output
review=no
```

As expected: the label does not exist yet.

## 5. The screen on the last 30 merges on `main`

A script in `/tmp` (not committed): for each of `git rev-list --merges --first-parent -n 30 origin/main`, the diff
`fresh_review.diff_text(<merge>^1, <merge>^2)`, screened by `egress_screen.screen_text` with target `claude` and the
kit's config with the boundary `client`, as `ci_review.py prepare` screens.

- 30 merges: 24 sent, 6 held.
- By reason: size over 200,000 bytes, 6 (262,725; 522,136; 1,437,162; 4,003,724; 8,524,855 and 27,778,283 bytes);
  `secret:openai-anthropic-key`, 1, in the 27 MB diff (`c179b45de4cd`, vendored crates), the `sk-` match inside a
  word that is the owner's question.
- No other pattern held a diff.

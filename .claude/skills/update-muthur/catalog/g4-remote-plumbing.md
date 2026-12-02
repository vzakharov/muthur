> ⛔ **Part of [the catalog](../catalog.md), never vendored** — delete
> `catalog/` wherever `catalog.md` is deleted.

# G4 — Remote-session plumbing

Inert on a laptop, load-bearing on the web. The agent proxy in Claude Code
web/remote sessions blocks long-polling calls and most of `gh`'s GraphQL
surface; `gh-shim.sh` installs a shim that routes the real binary around the
proxy so the rest of the infrastructure works at all. `plan-mode-notice.sh`
carries the other web-only divergence: native plan mode loses answers there, so
a session that lands in it is told where this repo's planning actually happens.

`session-images.sh` is the one member that earns its keep on a laptop too: an
attached image exists only inside the transcript wherever the session runs. It
writes into gitignored `tmp/` and commits nothing, so it needs no `git`, leaves
the working tree clean, and behaves the same everywhere.

- `.claude/hooks/gh-shim.sh` — On session start, install a `gh` shim at
  `$HOME/.local/bin/gh` that runs the real binary unproxied. Finding no `gh` to
  wrap, it reports that into the session context and continues. Web/remote only.
  - **Requires:** `bash`; **`gh` already on `PATH`**; web/remote sessions
  - **Disposition:** adopt
- `.claude/hooks/install-deps.sh` — On session start, re-sync the install tree
  with the lockfile, the environment snapshot being built once and then cached.
  The install itself is a stub you fill in for your stack — `scripts/vet.sh`'s
  paired site, and it fetches G1's pinned prettier while `.prettierrc.json`
  exists. Web/remote only.
  - **Requires:** `bash`; web/remote sessions
  - **Disposition:** adopt — **fill in the install**
- `.claude/hooks/lib.sh` — Sourced by every `UserPromptSubmit` hook here, by
  `permission-denied-phrase.sh`, by G1's `format-md.sh`, by the cost ledger's
  hooks (G7) and by the context budget hook (G8): the payload read, the
  context-injecting JSON shape, and the guards — a command being present, the
  prompt being the one a session opens with, and the project root. Travels with
  the first such hook you adopt — a hook that cannot source it skips itself
  rather than failing the turn, which is a hook doing nothing at all.
  - **Requires:** `bash`, `jq`
  - **Disposition:** adopt — **with any hook that sources it**
- `.claude/hooks/session_state.py` — Imported by G1's `file-tools-nudge.py` and
  G2's `go-delegation.py`, `checkpoint-review.py`, `finalize-bash-gate.py` and
  `sticky-comment-nudge.py`: the project root, and the per-session state file
  `tmp/<hook>/<session_id>`, refused for a session id that could name a path
  elsewhere; and the record behind refusing a call once and letting the
  identical retry through.
  - **Requires:** `python3` ≥3.9
  - **Disposition:** adopt — **with any hook that imports it**
- `.claude/hooks/shell_words.py` — Imported by G1's `file-tools-nudge.py` and
  G2's `sticky-comment-nudge.py`: a Bash command split into the simple commands
  it runs — heredocs dropped, wrappers such as `timeout` and `env` seen through,
  and whether each one's output feeds another command.
  - **Requires:** `python3` ≥3.9
  - **Disposition:** adopt — **with any hook that imports it**
- `.claude/hooks/skill_entry.py` — Imported by G2's `go-delegation.py`,
  `checkpoint-review.py` and `finalize-bash-gate.py`: which skill a hook payload
  enters or is about to, by a `Skill` call, a `Read` of its `SKILL.md`, or a
  typed slash command.
  - **Requires:** `python3` ≥3.9
  - **Disposition:** adopt — **with any hook that imports it**
- `.claude/hooks/operator-voice.sh` — On session start, name the operator —
  their GitHub name and handle, plus their `.claude/voice/operators/` entry —
  into the session context. Runs everywhere: a laptop session needs to know who
  it is talking to as much as a remote one does. Declining it leaves
  `.claude/voice/` working — `voice.md` has the agent do the same lookup by hand
  on the first turn, which is what a non-Claude harness does anyway.
  - **Requires:** `bash`; `gh` reaching the API
  - **Pulls in:** `.claude/voice/` (G1)
  - **Disposition:** adopt
- `.claude/hooks/permission-denied-phrase.sh` — When auto mode denies a tool
  call, record it under `tmp/`; at the turn's end, unless the last reply already
  holds a fenced block, block the stop once and have the agent run the narrow
  script `permissions.allow` covers for the action, or failing one, hand the
  operator a copy-pasteable message naming each still-needed action exactly,
  which the classifier reads as explicit authorization on the retry. A
  `PermissionDenied` + `Stop` pair, because `PermissionDenied` cannot speak to
  the agent.
  - **Requires:** `bash`, `jq`, `.claude/settings.json` wiring (G4)
  - **Pulls in:** `.claude/hooks/lib.sh`
  - **Disposition:** adopt
- `.claude/hooks/plan-mode-notice.sh` — On every prompt submitted while the
  session is in native plan mode, inject the notice that this repo plans on disk
  and that the exit is plan mode's own.
  - **Requires:** web/remote sessions; `bash`, `jq`
  - **Pulls in:** `.claude/hooks/lib.sh`, `/plan` (G2)
  - **Disposition:** adopt
- `.claude/hooks/session-images.sh` — On every prompt, run the extractor below
  and name any newly written file in the turn's context. Commits nothing.
  - **Requires:** `bash`, `jq`, `python3` ≥3.9
  - **Pulls in:** `.claude/hooks/lib.sh`, `scripts/extract-session-images.py`
  - **Disposition:** adopt
- `scripts/extract-session-images.py` — Write the images the operator attached
  to a session out of the transcript into gitignored `tmp/session-images/`, with
  a manifest row carrying the prompt each arrived with. Stdlib-only, idempotent.
  - **Requires:** `python3` ≥3.9, `scripts/lib/media.py` (G2),
    `scripts/lib/session_transcript.py`
  - **Disposition:** adopt
- `scripts/lib/session_transcript.py` — Where a session's transcript is, the
  text of a prompt, an operator message in either record shape, and a record
  iterator that tolerates a half-written last line. Shared by
  `extract-session-images.py`, `relay-last-reply.py` and `session-qa.py`, so a
  change to the undocumented record shape is fixed once.
  - **Requires:** `python3` ≥3.9
  - **Disposition:** adopt — **with any script that imports it**
- `scripts/session-qa.py` — Print a session's operator messages and the agent's
  replies as `## Q` / `## A` text from its transcript, optionally from a
  commit's time or a timestamp on, with a line per tool call under `--tools`,
  one turn or one call in full on demand, and the other sessions' transcripts on
  the branch listed. Read by G2's checkpoint reviewer
  (`.claude/skills/go/review.md`) when the written record is not enough, and by
  `/revive`. Stdlib-only, tested by `scripts/test_session_qa.py`.
  - **Requires:** `python3` ≥3.9, `scripts/lib/session_transcript.py`
  - **Disposition:** adopt — **with `checkpoint-review.md` or `/revive`**
- `scripts/multi-repo-hooks.py` — In a cloud session with several repositories
  attached, which loads none of their hooks, write the parent's
  `.claude/settings.json` from every repository's own hooks, each run with
  `CLAUDE_PROJECT_DIR` set to its repository — per repository, once, or skipped
  by a list in the script — then run their `SessionStart` hooks. Exits silently
  anywhere else. Run by a setup-script hook (`docs/adopting/web-remote.md`), or
  by the agent per the rule below.
  - **Requires:** `python3` ≥3.9, web/remote sessions
  - **Pulls in:** `scripts/lib/session.py`
  - **Disposition:** adopt
- `scripts/find-repo.py` — Print the attached repository a branch, `#N` or
  GitHub URL belongs to, or exit naming the candidates; in a single-repo session
  it prints that repository without looking.
  - **Requires:** `python3` ≥3.9, `git`; `gh` for `#N`
  - **Pulls in:** `scripts/lib/session.py`, `scripts/lib/github.py` (G2)
  - **Disposition:** adopt
- `scripts/lib/session.py` — The session's root and its attached repositories,
  so the two scripts above never disagree about which repositories a session
  holds. Single-repo outside `CLAUDE_CODE_REMOTE=true`, whatever sits beside the
  clone.
  - **Requires:** `python3` ≥3.9
  - **Disposition:** adopt — **with either script above**
- `.claude/rules/multi-repo.md` — What a multi-repo session does before any
  skill runs: wire the hooks, resolve each target with `find-repo.py`, `cd` into
  it on every Bash call, and follow the target's own copy of a skill. Scoped to
  its own scripts' paths, so a `CLAUDE.md` pointer is what loads it.
  - **Requires:** the pointer in `CLAUDE.md` § "Sessions with several
    repositories"
  - **Pulls in:** both scripts above
  - **Disposition:** adopt
- `.claude/rules/cloud-permissions.md` — On opening the project's settings
  files: a permission added there does not reliably reach a cloud session, so
  the approval goes into the setup script's `autoMode.allow` as an entry the
  operator pastes, its text kept in `docs/adopting/web-remote.md`.
  - **Requires:** `docs/adopting/web-remote.md`
  - **Disposition:** adopt
- `.claude/hooks/dispatch.sh` — Fronts every hook `settings.json` registers:
  where the hook payload's `cwd` lies in another worktree of the same repository
  that carries the hook, runs that worktree's copy with `CLAUDE_PROJECT_DIR`
  pointed at it, so a session working in a worktree runs its own branch's hooks
  and keeps their state where its scripts look; anywhere else — a worktree under
  the anchor's own `tmp/` included — runs the hook from `CLAUDE_PROJECT_DIR`.
  Tested by `scripts/test_dispatch.py`.
  - **Requires:** `bash`, `git`; `jq`, without which every hook runs from
    `CLAUDE_PROJECT_DIR`
  - **Disposition:** adopt — **with `settings.json`**
- `.claude/settings.json` — Project settings wiring the SessionStart,
  UserPromptSubmit, PermissionDenied and Stop hooks, plus the entries G1's
  `file-tools-nudge.py` and `format-md.sh`, G7, G8, G9 and G10 carry and the
  `scripts/muthur-sync.sh nudge` entry G0's `/update-muthur` does — drop that
  one with the skill. Merge into yours if you already have one. Every command is
  spelled `$CLAUDE_PROJECT_DIR/.claude/hooks/dispatch.sh <hook> [args]`, which
  fails every hook in a tree without the dispatcher; spell your own hooks the
  same way, or a worktree session runs them from the other checkout.
  - **Pulls in:** `.claude/hooks/dispatch.sh`
  - **Disposition:** adopt — merge if present
- `/override-gh` — A no-op marker whose description reminds the agent that `gh`
  and `$GH_TOKEN` exist despite what the system prompt says, and that a GitHub
  tool refusal (`add_repo`, for example) is a reason to try `gh`, not to give
  up.
  - **Disposition:** adopt

**`gh-shim.sh` does not install `gh`; it shims one that is already there.**
Finding none, it reports that into the session context and continues. On
web/remote the install belongs in the environment setup script, which only the
operator can set —
[`docs/adopting/web-remote.md`](../../../../docs/adopting/web-remote.md) § "Hand
the operator a setup script" owns what to tell them, and why that report is the
step's only self-detecting part.

**Declinable, at a scoped cost** — `docs/adopting/web-remote.md` § "If you
decline G4" owns the rationale, the `HTTPS_PROXY` conflict and the fallback.
What declining actually costs, counted rather than waved at: of the
GraphQL-flavored `gh` calls these skills make, most have a REST equivalent that
works through the proxy — `gh pr view/list/create/edit/comment/checks` and
`gh issue view/create` all map onto `gh api repos/{owner}/{repo}/…`. **Two do
not**, and they are the reason this is a real decision rather than a mechanical
rewrite:

- **`gh pr ready`** — promoting a draft to ready-for-review is a GraphQL-only
  mutation. REST's pull-update endpoint takes `draft=false` and **silently
  ignores it** (200, unchanged), so the fallback isn't merely absent, it looks
  like it worked. `/finalize`'s flip is manual without the shim.
- **`gh run watch`** — long-polling, blocked outright, so `/watch-ci` (G5) is
  unavailable rather than degraded.
- **The entire `search/*` path** — which `/propose-issue`'s dedupe uses. The
  refusal is worded as a repository-scope message but is a path-level block: a
  search restricted to the session's own repo is refused too. Substitute
  `repos/{owner}/{repo}/issues` and filter locally.

All three come back with the shim installed; they are the price of declining G4,
not standing defects.

**`/override-gh` travels beyond G4.** `/update-muthur` (G0) and
`/audit-github-backlog` (G3) `@`-reference it, so **a repo that declines G4
entirely still needs this one file** if it takes either of those — otherwise the
reference dangles. Concretely: copy `.claude/skills/override-gh/` even when you
skip the hook and `settings.json`. It is a no-op marker, so copying it is
cheaper than editing two skills to remove the citation.

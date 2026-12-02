> ⛔ **DRAFT — DO NOT IMPLEMENT.** This plan is not approved. Do not edit source
> while this file is named `*.draft.do-not-implement.md` — prep and spikes go in
> `tmp/`. On an explicit operator go-ahead, `git mv` it to `*.in-progress.md`
> and delete this banner (quoting the go-ahead in the commit) _before_ touching
> code.

# `/revive` — rebuild a session whose cache went cold, from its transcript

## Goal

A session whose prompt cache expired is today either relayed beforehand (the
keepalive's last wake runs `/relay park`, paying for a summary nobody may ever
read) or re-cached in full when its operator comes back. `/revive` is the third
way: the operator types `/clear`, then `/revive`, and the **new** agent rebuilds
the picture from what the dead session left on disk — its transcript and the
branch — so the summary is paid for only when somebody actually returns.

The whole mode rests on one assumption the operator will test after this branch
lands: that a cold session's transcript is still on the VM when its operator
comes back, because a `/clear` keeps the container. Everything here is behind
`MUTHUR_EXPERIMENTAL_REVIVE=on` until that holds.

## The flow

1. **The cold-cache guard's stop** (`.claude/cold-cache/hooks/cold_cache.py`)
   adds, under the flag, a third way on:
   `or type /clear, then /revive <session-id>` — the stopped session's own id,
   which is what disambiguates it from every other transcript on the VM.
2. **The keepalive's last wake** (`.claude/keepalive/hooks/keepalive.py`), under
   the flag, does not park: it starts no watcher and replies with one line — the
   cache expires in about five minutes (`MUTHUR_CACHE_KEEPALIVE_LEAD`), and
   after that the way back is `/clear`, then `/revive <session-id>`. Renewals
   before it are unchanged, and so is an operator's explicit "park".
3. **`/revive [<session-id>] [<follow-up>]`** in the fresh session:
   1. **Find the predecessor.** The id given, else
      `scripts/session-qa.py --predecessors`: the other transcripts in this
      project directory whose last record sits on the current branch, newest
      last, each with its first and last timestamp, operator-turn count and
      first prompt line. Sessions `revive.md` already covers through their end
      are dropped. One left → that one; several → the newest, named in the
      report beside the others; an ambiguity the listing cannot settle (two
      live-looking sessions on one branch) is asked as numbered prose.
   2. **Read what earlier revives learned.**
      `docs/remove-before-merging/revive.md` when it exists; its `Covers:` lines
      say how far each session was read, so the predecessor is read only past
      its mark.
   3. **Read the conversation.**
      `session-qa.py --session <id> [--after <ts>] --turns` into
      `tmp/revive/<id>.md`: every operator message and agent reply, numbered by
      turn, each turn's heading carrying its tool-call count; artifact comments
      sent to Claude as `## C` entries. Then the branch: `git log` against the
      base, the PR, any plan file.
   4. **Drill only where the picture has a hole**, cheapest first:
      `--turn N --tools` lists one turn's calls with their ids,
      `--call <tool_use_id>` prints one call's input and result in full.
   5. **Write `revive.md`**, commit, push (§ "The file").
   6. **Split the estimate**: the predecessor's is revised down to the work done
      there (`estimate.py set --session <id>`), the remainder becomes this
      session's — `/relay` Step 1's rule, run by the successor instead.
   7. **Report**: one short paragraph on where the work stands and the last
      thing the predecessor asked or proposed, then the follow-up if one came
      with the command (dispatched as `/relay take` dispatches a Next step);
      otherwise stop and wait. A revived session is continued work.
   - **No transcript on disk** (the assumption failed, or another VM): on the
     web the same web session still holds the pre-`/clear` history, so a
     subagent pages it with `list_events` into `tmp/` — `/relay`'s § "The
     predecessor's transcript" route — and the report says the disk copy was
     missing, since that is the experiment's answer.

## The file

`docs/remove-before-merging/revive.md`, one file for the branch's whole history,
rewritten (not appended to) by each revive, swept by `/finalize` with the rest
of the directory.

- **Opens with `Covers:` lines**, one per session read:
  `Covers: <session-id> through <timestamp>`. The next revive reads its
  predecessor past that mark, so a chain A → B → C reads A once.
- **Then the summary sections shared with `/relay`** (DRY notes), written for an
  agent that has to carry on, not for the record.
- **Main file at most ~400 lines.** Past that, a self-contained side story — a
  dead end explored at length, a sub-thread finished and closed — moves to
  `revive-<slug>.md` beside it, and the main file keeps one line per side file
  saying when to read it. A later revive may fold side files back or split
  further.
- Unlike `relay-<N>.md` there is no numbering: one session's revive overwrites
  the previous one's, which git keeps.

## Changes

- **`scripts/session-qa.py`**: `--session ID`, `--after TIMESTAMP`, `--turns`,
  `--turn N`, `--call ID`, `--predecessors`; artifact-comment entries. Listing
  and lookup helpers go to `scripts/lib/session_transcript.py`. Tests in
  `scripts/test_session_qa.py`.
- **`.claude/skills/revive/SKILL.md`**: the procedure above.
- **`.claude/skills/relay/summary.md`** (new): the summary sections relay Step 2
  lists as 1–8, moved out of `relay/SKILL.md`, which points at it and keeps
  section 9 (Last agent turn) and its relay-only rules.
- **`.claude/cold-cache/hooks/cold_cache.py`** + its `CLAUDE.md` + test: the
  flag-gated way on.
- **`.claude/keepalive/hooks/keepalive.py`** + its `CLAUDE.md` + test: the
  flag-gated last wake.
- **Catalog**: `/revive` beside `/relay` in G2, pulling in `session-qa.py`.

## Decisions

- **Name `/revive`.** Not an instruction token on the approval-gate list, says
  what it does. Alternatives: `/resume` (a built-in), `/recall` (reads as
  memory).
- **Flag `MUTHUR_EXPERIMENTAL_REVIVE=on`**, read by the two hooks only. The
  skill itself runs whenever typed: the flag gates what the hooks suggest, not
  what an operator may ask for.
- **The guard names the session id** rather than leaving `/revive` to guess:
  several cold sessions on one VM is the normal case once this is used twice,
  and the guard is the one place that knows which session the operator is
  standing in.
- **The skill's description lands unstaged.** A new skill adds a line to every
  session's skill listing, which `.claude/rules/staging.md` would stage — but
  the test this branch exists for runs `/revive` on this branch after a
  `/clear`, so a staged copy would make the test impossible. Only this session
  is on the branch.
- **Artifact comments are matched by their documented heading**
  (`[Artifact comment sent to Claude]`) on a non-operator user record. The
  record shape is unverified — no transcript at hand carries one — so the PR
  says so and the test session is the place to leave one.

## DRY notes

- **Transcript reading is extended, not duplicated.** `scripts/session-qa.py`
  already prints a session's questions and answers through
  `scripts/lib/session_transcript.py` (`iter_records`, `operator_message`,
  `COMMAND_ENVELOPE`); the new flags extend that script rather than start a
  `revive.py` beside it, since every one of them is "read a session transcript"
  and the checkpoint reviewer gains them for free. Predecessor listing and
  lookup-by-id are general enough for the lib.
- **The summary sections are shared through one file.** Standing constraints,
  the conversation's verbatim/condensed rules, Intent, Decisions, Errors, State,
  Pointers and Next step are the same for a relay and a revive, so they move to
  `relay/summary.md` and both skills point there. What stays apart: relay's Last
  agent turn (a revive's reader has the transcript) and numbering; revive's
  `Covers:` lines and side files.
- **The `/clear` → `/revive` hint is a one-line string in two hooks.** The
  keepalive and the cold-cache guard ship as separate catalog groups with no
  shared module of their own (both import `.claude/costs/lib/`, which is the
  ledger's and has no business holding a hint), so the line is duplicated and a
  test holds the two equal — the pattern `KEEPALIVE_MARK` in
  `scripts/relay-last-reply.py` already uses.
- **The estimate split reuses `estimate.py set --session`**, which exists.

## Not in scope

- Updating `revive.md` as the revived session keeps working. That would spend
  the live session's tokens on a summary nobody may read — the cost this mode
  exists to avoid; the next revive reads past the `Covers:` mark instead.
- Changing `/relay` beyond moving its sections out.

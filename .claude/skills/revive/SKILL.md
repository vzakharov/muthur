---
description: >-
  EXPERIMENTAL. Rebuild a session whose prompt cache went cold, in a fresh
  session, from the cold session's transcript and the branch — the summary a
  relay would have paid for up front, paid only when somebody comes back.
  Invoke as `/revive [<session-id>] [<follow-up>]` after `/clear`, in the same
  container — or anywhere on the web, given the cold session's `session_…` id.
  Use when the operator types `/revive`, or takes up the `/clear`, then
  `/revive` that the cold-cache stop or the keepalive's last wake offers.
---

`/relay park` writes a session's summary before anyone knows whether it will be
read, at the price of a turn over the whole cached context. `/revive` writes it
afterwards, in a fresh session, from what the cold one left behind: its
transcript, still on disk because `/clear` keeps the container, and the branch.
So the cost lands only on a session somebody actually came back to, and the
agent paying it is the one that needs the picture.

**The cold session is the predecessor**, the session running this is the
reviver. The cold-cache guard (`.claude/cold-cache/`) offers this way back, and
so does the keepalive's last wake (`.claude/keepalive/`) under
`MUTHUR_CACHE_KEEPALIVE_PARK=off`; where the wake parks instead, Step 0 picks
the park up.

## Argument shape

The argument is the follow-up: what the operator would have typed next in the
predecessor, a skill in it named bare. A first token naming a transcript —
`session-qa.py --session <token>` finds it — is instead an override of Step 1's
pick, and the follow-up is what comes after it. A web session id (`session_…`)
is such a token too, read from the server rather than from disk (Step 1).

## Step 0 — Take a parked summary

A predecessor that parked — `/relay park`, asked for or run by the keepalive's
last wake — already paid for the summary this skill would write. So a `/revive`
whose first token names no transcript checks for one before reading any
transcript: taking it is `/relay take` without the line to copy.

The branch's current summary is the one `@.claude/skills/relay/SKILL.md` Step 2
names, and it is the predecessor's park when no commit but a merge has landed on
the branch since the one that last wrote it — this prints nothing:

```bash
git log --first-parent --no-merges --oneline "$(git log -1 --format=%H -- <summary>)"..HEAD
```

A commit past it is work after the park, which the summary does not hold; then,
or with no summary on disk, go on to Step 1.

Otherwise run `/relay take` on the checked-out branch from its Step 2, the
follow-up given with `/revive`, if any, taking the summary's Next step's place:
the operator is here saying what comes next. Steps 1–7 do not run — the park
already split the estimate and wrote what `revive.md` would hold.

## Step 1 — Find the predecessor

A bare `/revive` has to be enough: an operator returning to a cold session has
nothing to copy an id from but a stop they may never have seen.

`python3 scripts/session-qa.py --predecessors` lists the other sessions'
transcripts beside this one whose last record is on the checked-out branch,
oldest first, each with its first and last timestamp, operator-prompt count and
opening prompt. Drop those `revive.md` covers through their last timestamp (Step
2).

- **One left** → that one.
- **Several** → the newest. `/clear` replaces a session with the next one, so
  the transcripts on a VM form a chain and the newest is the one just cleared;
  the report names the others. Two that overlap in time are parallel sessions
  rather than a chain — two terminals on one checkout — and are asked about as
  numbered prose before anything is read.
- **None** → `--any-branch` shows whether the predecessor sat on another branch
  (one never renamed past its auto-branch, say); report what it shows and stop
  rather than reviving work from another branch.

**A `session_…` argument names a web session**, whose transcript the Claude Code
Remote tools read from the server from any container: a subagent pages it with
`list_events` into `tmp/revive/`, per `@.claude/skills/relay/SKILL.md` § "The
predecessor's transcript", and the steps below read that instead of a dump. That
is how a new session on another VM revives a cold one: opened on the cold one's
branch with `/revive <session id>` as its prompt, it needs no relay summary.

**No transcript on disk** — the container was replaced after all — is the
experiment's answer, and the report says so first. On the web the same web
session still holds the history from before `/clear`: a subagent pages it with
`list_events` from the Claude Code Remote tools into `tmp/revive/`, per
`@.claude/skills/relay/SKILL.md` § "The predecessor's transcript", and the steps
below read that instead.

## Step 2 — Read what earlier revives learned

`docs/remove-before-merging/revive.md`, when the branch has one, and the side
files its own lines say the work at hand needs. It opens with one line per
session it was written from:

```text
Covers: <session-id> through <timestamp>
```

A mark says how far the file's sections reach, not what is left to read: Step 3
reads covered sessions' dumps too, and Step 5 folds in only what lies past a
mark. A predecessor that was itself a reviver needs no mark for its own
predecessor: what that one held is in the file already.

## Step 3 — Read the conversation, then the branch

Every transcript Step 1 listed is dumped onto the branch, covered ones included,
a rerun rewriting the same files:

```bash
python3 scripts/session-qa.py --session <id> --dump docs/remove-before-merging/revive/
```

A dump is the conversation as it was said — every operator message, artifact
comment and agent reply, each turn opened with its tool-call count — where
`revive.md` condenses the replies. It is cut between turns into parts a `Read`
takes whole, named by when its session started, so the parts sort in time and
outlive the container with the branch.

`Read` the newest parts whole until about 20,000 characters are read. The older
ones stay on the branch for a question that points into them, `revive.md`
standing in for them meanwhile, and the report names them. Then the branch:
`git log` against the base, the PR, the plan file under `docs/plans/` by its
current name.

Hold the picture against Step 5's sections and ask which ones the reading left
blank or uncertain — usually State, or a decision taken between two replies.

## Step 4 — Drill only where the picture has a hole

Cheapest first, stopping as soon as the question is settled:

1. `session-qa.py --session <id> --turn <n>` — the turn the hole sits in, with
   one line per tool call and its id;
2. `session-qa.py --session <id> --call <tool_use_id>` — one call's input and
   result in full.

A question the branch settles — what a commit changed, what a file says now — is
settled from the branch, never from a tool output that may since have been
superseded.

## Step 5 — Write `revive.md`

`docs/remove-before-merging/revive.md`, one file for the branch's whole history.
Each revive folds what lies past the `Covers:` marks into the sections already
there, editing only the parts that change; it rewrites the file whole only where
the structure changes — a split into side files, a fold back.

- **The `Covers:` lines first**: every one the old file carried, then the
  predecessor's, through the timestamp of the last entry in its dump.
- **Then `@.claude/skills/relay/summary.md`'s sections**, over everything the
  file now covers: the old file's sections folded together with what this
  reading added, never a second set beside them.
- **At most about 400 lines.** Past that, a self-contained side story — a dead
  end explored at length, a sub-thread finished and closed — moves to
  `docs/remove-before-merging/revive-<slug>.md`, and the main file keeps one
  line per side file saying when to read it. What every reader needs stays in
  the main file: the standing constraints, the open thread of the conversation,
  State and Next step. A later revive may fold a side file back or split
  further.

Commit and push. `/finalize` sweeps the directory with the rest.

## Step 6 — Split the estimate

Where the cost ledger ships (`.claude/costs/`), the predecessor's estimate
covers the whole task and this session would claim it again. Revise the
predecessor's down to the work done there —
`python3 .claude/costs/estimate.py set --session <id> --part …` — and set the
remainder as this session's, the split `@.claude/skills/relay/SKILL.md` Step 1
makes in a relay, made here by the session that knows how it ended.

## Step 7 — Report, then the follow-up

The reply opens with the predecessor — its id, and on the web the session's link
— then a short paragraph: where the work stands, and the last thing the
predecessor asked or proposed that has no answer yet, quoted. It ends with
`revive.md`'s size in lines.

A follow-up given with the command is dispatched as
`@.claude/skills/from-branch/SKILL.md` Step 6 dispatches one, as though the
operator had just sent it to the predecessor. With none, stop: the operator's
next message is the answer to the quoted question, or a new one.

A revived session is continued work (CLAUDE.md § "Plan mode & questions in web
sessions"), and it does not keep `revive.md` current as it goes on: that would
spend its own tokens on a summary nobody may read, which is the cost this skill
exists to avoid. The next revive folds this session's turns in past the marks
instead.

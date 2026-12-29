> ⛔ **DRAFT — DO NOT IMPLEMENT.** This plan is not approved. Do not edit source
> while this file is named `*.draft.do-not-implement.md` — prep and spikes go in
> `tmp/`. On an explicit operator go-ahead, `git mv` it to `*.in-progress.md`
> and delete this banner (quoting the go-ahead in the commit) _before_ touching
> code.

# `/merge then handle` — land first, work the review afterwards

## Request

> let's add a "/merge then /handle" mode: the agent finalizes (if not already
> finalized), merges (under the same usual caveats), and only then starts
> handling the code review/comments left in the (now-merged) PR. This is useful
> for cases where the operator has tested the deliverable visually/physically,
> and they don't want for the code review to hold up its delivery to trunk. Once
> the original PR is merged, the agent starts working on the review in the same
> session (saving context on re-exploring what the codebase is about) as a new
> /task. See if there are any edge cases (e.g. five-percent verdicts) that need
> to be considered

## The shape

`/merge [<target>] [no vet] then handle [<handle's own arguments>]`. The skill
name is bare because the Claude app refuses a slash command inside another's
argument. `and handle`, and an ask in words that puts the merge first, count the
same. `/handle and merge` keeps its meaning: the work comes first, so the merge
is held.

Two halves, each with one home:

1. **The merge**, unchanged except for one gate entry. Today unanswered feedback
   stands the merge down, which is exactly what this mode is asked not to do. So
   the feedback is _read_ instead of counted (below).
2. **`/handle` on a merged PR**, a lane that does not exist today and is useful
   on its own: after a bare `/merge` the hook landed, or after the operator
   clicked Merge on GitHub and then left comments. A fresh branch off the PR's
   base, the export committed there, the feedback handed to `/task`.

## Edge cases, and what each gets

I read "five-percent verdicts" as the rare outcomes: the review that turns out
to matter for the merge itself, and the checkpoint review's rare
`relay`/`fixed-relay`.

- **The rare post that should stop the merge.** Every awaiting post is read
  before the merge. It stands down on one that asks for the merge to wait, on
  another reviewer's standing `CHANGES_REQUESTED`, and on one naming harm a
  follow-up would arrive too late for (data lost or exposed, a step that cannot
  be taken back, a base that no longer builds) unless the diff shows it wrong.
  Everything else waits, however right or large.
- **A stand-down for any other reason** runs neither half. Working the review on
  the open PR instead would change the diff the operator tested.
- **The attestation hides the review.** Verified: the "awaiting" test takes any
  agent post as an answer, and `/finalize` posts its attestation right before
  the gate, so a review body or plain comment left before it reads as answered.
  This is a live bug in today's gate and the bare-`/merge` hook too. The loop's
  sticky comments stop counting as answers.
- **Second round on the old threads.** The replies go to the merged PR's
  threads, so a reviewer who disagrees answers there, while `/handle` on the
  follow-up exports only the follow-up PR and reports "none". The follow-up's
  body carries `Follows up #<n>`; the exporter and the merge gate read it and
  count that PR's threads too.
- **The merged PR's "seen" record** is looked up on the merged head, where it
  never is. It is read off the checked-out branch for a merged PR.
- **Checkpoint review `relay` before the merge** carries the whole command to
  the successor. **`fixed-relay`, or the context budget's notice, after it**
  relays from the follow-up branch, since a summary committed on a landed branch
  reaches nobody.
- **The PR was already merged** when the command arrives: skip to the second
  half. **Nothing awaits after the merge**: report and stop, no empty branch.
  **A follow-up is already open**: work goes there, not to a second one.
- **The keepalive watcher** normally stopped by a merge keeps running, and the
  merge is reported before the review work starts rather than at its end.

## Changes

1. `.claude/skills/merge/SKILL.md` — the argument, § "Then handle", description
   (staged first, being always-loaded).
2. `.claude/skills/finalize/merge.md` — § "Under `then handle`", the "Anywhere"
   entry pointing at it, the end of § "Merging". One line in
   `finalize/SKILL.md`.
3. `.claude/skills/handle/after-merge.md` (new, loaded only when it applies) and
   its pointers in `handle/SKILL.md`; `from-branch` and `plan` § "Scope" and
   CLAUDE.md's no-plan-cycle clause (staged) name the exception.
4. `.claude/skills/pr/SKILL.md` Step 4 — the `Follows up #<n>` line.
5. `scripts/gh_export/awaiting.py`, `previous.py`,
   `scripts/export-github-item.py` — sticky comments, the merged PR's record,
   followed PRs.
6. `.claude/merge-gate/hooks/merge_gate.py` — the same followed-PR test.
7. Tests for 5 and 6; catalog entries.

## DRY notes

- The merged-PR lane lives in `/handle` alone; `/merge then handle` enters it
  rather than carrying a copy. The gate's exception lives in `finalize/merge.md`
  alone, since both routes to a merge already walk that gate.
- "Awaiting" keeps one predicate, `awaiting_rows`. The followed-PR union goes
  into the exporter so that its count stays `/handle`'s only verdict: the hook
  and the prose gate inherit it with no edit. The merge gate calls the predicate
  itself, so it needs its own loop, sharing the function that reads the line.
- The sticky markers get a third copy (`pr-comment.sh`, the nudge hook, and
  `gh_export`). Importing the hook's would tie `scripts/` to a hook an adopter
  may not take; the existing equality test covers the new copy instead.
- Declined: a separate `/merge-then-handle` skill. It would restate both halves
  and be a second entry for an ask to merge, which `/merge` exists to be the one
  of.

## Accepted costs

- One session's cost row sits under one branch, so the merged branch's row moves
  to the follow-up's when the session does.
- A bare `/merge` now stands down over an unanswered comment that predates the
  attestation, where it used to merge past it.

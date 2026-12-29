# Handling a PR that has merged

Loaded by `@.claude/skills/handle/SKILL.md` Step 1 when its target is a merged
PR, and by `@.claude/skills/merge/SKILL.md` § "Then handle" right after a merge.

A commit pushed to a landed branch reaches nobody, so the review is worked on a
branch of its own, the **follow-up**, and lands as a PR of its own. The PR's
commits, title and body stay as they landed; its threads are where the reviewers
are answered.

1. **Export the merged PR** with `python3 scripts/export-github-item.py <n>`,
   fresh even when the merge gate just took one. With `none` awaiting and no
   extra guidance, `rm -rf docs/pr/<n>`, say that nothing awaits an answer and
   that `/handle #<n>` works a review that arrives later, and stop: no branch.
2. **An open follow-up is the target**, never a second one beside it. The
   export's timeline cross-references an open PR whose body says
   `Follows up #<n>`. Attach to that and go on from `/handle` Step 2, whose
   export takes this PR's posts in. An open PR on the merged PR's own head
   branch is the target in the same way.
3. **Cut the follow-up off the base** — the merged PR's `baseRefName`, fetched
   until its tip holds the merge commit:

   ```bash
   git fetch origin <base>
   git checkout --no-track -b <merged-branch>-followup origin/<base>
   ```

   A name `origin` already has takes a number: `-followup-2`. The untracked
   export comes along; commit it as `/handle` Step 2 does and push, so that a
   session that dies here leaves a branch to pick up. In a session that started
   on an auto-branch, `@.claude/skills/from-branch/SKILL.md` Steps 2, 4 and 5
   run around this checkout, the follow-up being their target. The operator's
   ask is the permission a harness wants before a push to a new branch.

4. **Hand the awaiting posts to `@.claude/skills/task/SKILL.md`** as its task,
   where `/handle` Step 3 would enter `/go`. The follow-up is a change of its
   own, reviewed apart from the one that landed, so whether it needs a plan is
   an open question again. A plan that hands off lists the replies it owes.
5. **Reply on the merged PR**, to each post where it stands, once the
   follow-up's PR exists: the reply names the commit and that PR, since the page
   the reviewer is reading will never show either. `/handle` Step 3's rule on
   replies holds otherwise, and so does its Step 5, for the follow-up.

**A branch with no PR that carries `docs/pr/<n>/`** is a follow-up whose session
stopped before opening one: attach to it, take the export again, and go on from
step 4.

**A relay due by now runs from the follow-up**, after step 3's push, as
`/relay handle` — in place of the bare `/relay` a `fixed-relay` verdict asks
for, too. A summary committed to the landed branch would reach nobody.

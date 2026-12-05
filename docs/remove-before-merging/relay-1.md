# Relay 1 — revive picks up a parked relay; keepalive park switch

Parked by the keepalive's last wake. No successor started.

## Standing constraints

None stated by the operator.

## The conversation

1. **Operator:**

   > let's have "/revive" first look for a relevant parked relay, if it exists.
   > use case: you don't have to go looking for transcripts, _and_ you can still
   > do "/clear /revive" without writing the entire "/relay take <branch>
   > blablabla" copypaste (easier to type). also maybe name
   > MUTHUR_EXPERIMENTAL_REVIVE better, because basically revive is enabled
   > either way, what the env sets is whether we want to skip parking in the end
   > of a coldening session.
   >
   > Also, now it says "it goes cold in 5 mins", while actually the timer resets
   > after this very message, so "it goes cold in an hour"

   **Agent:** routed via `/task` → planless `/go` (no plan; override word
   `plan`), renamed the branch, implemented, ran `/polish`, opened draft PR #285
   with a squash proposal. Reported the three changes and an action for the
   operator: rename `MUTHUR_EXPERIMENTAL_REVIVE=on` to
   `MUTHUR_CACHE_KEEPALIVE_PARK=off` in their environment settings (no fallback
   to the old name). Put one open call to them: whether `/revive`'s
   `description:` should mention the parked-summary path (left unchanged because
   a description edit means staging an always-loaded file). Named one known gap:
   talk after a park with no commit is missed, as `/relay take` already misses
   it. (verbatim in Last agent turn)

## Intent

`/clear`, then `/revive` is the short way back to any cold session, parked or
not; the env switch is named for what it decides — whether the keepalive's last
wake parks; the revive-pointer wake line tells the real expiry.

## Decisions

- **Relevance test for a parked summary** (`revive` Step 0): the commit that
  last wrote the current `relay-<N>.md` is the last non-merge first-parent
  commit on the branch. Beat a transcript-timestamp comparison, which needs
  transcripts on disk (useless in a new container) and is fuzzier. Accepted
  hole: post-park chat with no commit is not seen.
- **A transcript/`session_…` first token skips Step 0**: the operator picked the
  predecessor explicitly.
- **A follow-up given with `/revive` replaces the summary's Next step** when
  taking a park (unlike `/relay take`, where trailing text is status only): the
  operator is present saying what comes next.
- **Step 0 numbered "0"** to avoid renumbering the skill's existing steps and
  their in-file cross-references.
- **New env name `MUTHUR_CACHE_KEEPALIVE_PARK`** (default on, `off` = pointer),
  joining the `MUTHUR_CACHE_KEEPALIVE*` family. No back-compat alias for the old
  name.
- **Cold-cache guard offers `/clear, then /revive` with no env var**, but only
  when `.claude/skills/revive/SKILL.md` exists (as it already checks for the
  merge gate), since G9 is adoptable without G2's `/revive`; G9 catalog entry
  says so. This came from the polish subagent's question 1.
- **Wake line says "about an hour"**: the wake's own reply reads the cache and
  renews its one-hour TTL. `last_wake` lost its `lead` parameter.

## Errors and dead ends

None.

## State

- Branch `claude/revive-takes-parked-relay-s08dre`, draft PR
  https://github.com/vzakharov/muthur/pull/285 against `main`, title
  `feat: revive picks up a parked relay; keepalive gets a park switch`.
- Squash proposal posted (comment 7433092617) and tracked in
  `docs/remove-before-merging/squash-message.md`.
- `test_keepalive.py` and `test_cold_cache.py` pass; `scripts/vet.sh` not run
  (that is `/finalize`).
- No plan file; no CI watch, subscription or scheduled check-in.
- Estimate (this session, whole task): 2 h senior prompter — revive's pickup
  order and the relay/keepalive handoff wording are loop behaviour needing
  judgement of how sessions chain; 1 h middle developer — a renamed env switch
  across two hooks and their tests is routine. No remainder split off.

## Pointers

- `.claude/skills/revive/SKILL.md` § "Step 0 — Take a parked summary"
- `.claude/skills/relay/SKILL.md` § "`/relay park`" — report names the shorter
  way back
- `.claude/keepalive/hooks/keepalive.py` `last_wake`, `main` (env read);
  `.claude/keepalive/CLAUDE.md`
- `.claude/cold-cache/hooks/cold_cache.py` `REVIVE_SKILL`, `stop_text`;
  `.claude/cold-cache/CLAUDE.md`
- Catalog entries: `.claude/skills/update-muthur/catalog/g2-pr-loop.md`,
  `g9-cold-cache.md`, `g10-cache-keepalive.md`
- This session: https://claude.ai/code/session_016Z4TKniWVn2YkjuJ2bbd3W

## Next step

Wait for the operator. Pending from the last reply: whether to change
`/revive`'s `description:` to mention the parked-summary path (needs
`scripts/staged.sh stage .claude/skills/revive/SKILL.md` first, per
`.claude/rules/staging.md`); and the operator's own rename of the env var in
their environment settings. Landing is `/finalize`.

## Last agent turn

The agent's last turn before the relay, verbatim, appended by
`scripts/relay-last-reply.py`. It includes the turn's interim messages, usually
unneeded but harmless; the reply proper is usually its last paragraphs.

```text
This asks for a change to the repo (rung 1), so it goes to `/task`.

Now the branch rename, since this one is an opaque auto-branch and nothing is committed yet.

Renamed to `claude/revive-takes-parked-relay-s08dre`. No remote ref or PR existed, so there was nothing to clean up. Now the hooks.

Now the test:

The cold-cache guard now always offers the way back, so the flag comes out of it entirely:

Both suites pass. Now the prose: the two directory CLAUDE.mds first.

Now the main change, in the `/revive` skill:

Then the `/relay park` report, so it names the shorter way back:

Pushed. The planless route ends with `/go`'s tail, so I'll load it.

The work is already done and committed, so I'm going straight to `/polish`.

Now the docs that describe the offer, then the tests:

Pushed. Now Step 4, the PR.

The draft PR is open. Last step is the squash proposal.

Hi Vova. All three are done and in a draft PR. Now `/clear`, then `/revive` picks up a parked session without the copied `/relay take` line, the variable is renamed, and the wake line says the cache lasts about an hour.

https://github.com/vzakharov/muthur/pull/285

- **`/revive` looks for a parked summary first.** If the last non-merge commit on the branch is the one that wrote the current `relay-<N>.md`, the cold session parked. `/revive` then runs `/relay take` from its Step 2 and reads no transcripts. If you type something after `/revive` (e.g. `/revive finalize`), that runs instead of the summary's Next step. If anything was committed after the park, the summary is out of date and it falls back to reading transcripts. The `/relay park` report now mentions `/clear`, then `/revive` too.
- **`MUTHUR_EXPERIMENTAL_REVIVE` is now `MUTHUR_CACHE_KEEPALIVE_PARK`.** It's on by default; set it to `off` and the last wake just points at `/revive` instead of parking. The cold-cache stop no longer looks at any variable: it offers `/clear, then /revive` whenever the `/revive` skill is in the repo, so a project that took the guard without it isn't pointed at a skill it lacks.
- **"Expires in about 5 minutes" now says "about an hour".** The 5 was the watcher's lead time, and writing the line reads the cache, which resets it to a full hour.

**One thing only you can do:** if `MUTHUR_EXPERIMENTAL_REVIVE=on` is set in your environment settings, rename it to `MUTHUR_CACHE_KEEPALIVE_PARK=off`. No file in the repo can change that setting, and there's no fallback to the old name, so until you rename it the keepalive will go back to parking.

Decision for you: the `/revive` skill description still says it rebuilds "from the cold session's transcript" and doesn't mention the parked summary. It isn't wrong, and changing it means staging an always-loaded file, so I left it. Say if you want it changed.

Known gap: if someone talks in a session after a park but commits nothing, `/revive` will still take the older summary and miss that conversation. `/relay take` already behaves this way.

The keepalive and cold-cache tests pass; I haven't run the full `vet.sh`, which is `/finalize`'s job. The polish pass tightened three sentences, and the squash proposal is posted on the PR.
```

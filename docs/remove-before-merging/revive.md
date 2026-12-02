Covers: c98e9ad6-c14c-569d-83f5-b81b62d5329a through 2026-12-02T09:14:17.582Z

# Revive: claude/revive-stale-sessions-uhb7jc

## Standing constraints

- "keepalive при этом, конкретно в этом случае, не запускай, чтобы раньше можно
  было проверить" — scoped to session c98e9ad6 only, so its cache would go cold
  for the dogfood test. Later sessions run the keepalive as usual.

## The conversation

1. **Operator** (opening prompt, condensed past its first paragraph): "новый
   скилл, который "восстанавливает" сессии с протухшим кешем, может
   использоваться вместо relay, или когда по какой-то причине сессия НЕ
   релейнулась." Flow: the cold-cache warning additionally suggests "/clear,
   потом /<skill>"; the skill runs a script that extracts the question/answer
   turns (plus artifact comments) from the cold session's transcript, assumed
   still on the VM; the agent reads that plus the commit history and drills into
   specific turns and tool calls only where the picture has holes. The whole
   cost lands on the new agent, never on a session nobody may come back to. It
   writes a remove-before-merging file for the next agent, which a later revive
   continues from where this one read rather than from zero; ≤400 lines, side
   stories split into files read when needed; one file, not `-<N>` like relay;
   what relay and revive share (standing constraints etc.) DRY. Keepalive still
   runs, but its end says "через час я протухну … напиши `/clear` а затем
   `/<...>`". Gated by `MUTHUR_EXPERIMENTAL_<something>=on`. Test: let this
   session go cold, then try it. **Agent:** routed to `/task`, keepalive not
   started.
2. **Operator:** "наверное тут ещё нужно иметь в виду что если этот скилл
   запускается несколько раз на одной вм-ке, то транскриптов предыдущих сессий
   будет несколько, нужно это учитывать чтобы правильно находить "правильный""
   **Agent:** planned on draft PR #281, implemented: `session-qa.py` reading
   modes, `relay/summary.md` extracted, the skill, both hooks, catalog, flag set
   in `~/.claude/settings.json`, `/polish`, squash proposal. Reported done; the
   check is `/clear` then `/revive c98e9ad6-…` once the cache is cold. Caveats:
   the flag lives outside the repo; the artifact-comment record shape
   (`[Artifact comment`) is guessed, never seen in a real transcript.
3. **Operator:** "хм, мне не нравится формат, когда нужно говорить id сессии
   после revive. представь что сессия забыла нам сообщить правильную команду,
   что тогда делать человеку?" **Agent:** made bare `/revive` the main path
   (c92b3959): hints say only "`/clear`, then `/revive`"; the skill picks the
   newest uncovered transcript on the branch; overlapping ones are parallel
   sessions and get asked about; an id still overrides. Left the
   `description:`'s `[<session-id>]` alone, since editing it needs a staged
   copy.
4. **Operator:** "ещё у меня вопрос, пока ты DRY-ил relay vs revive, ты обратил
   внимание что в relay пишется только "сводка" каждого ответа агента в конце
   хода, а в revive -- полный ответ?" **Agent:** the full replies are only the
   raw input (`--turns` dump, ~13.5 KB of a 3.2 MB transcript); `revive.md`
   condenses them under the same `relay/summary.md` § 2 rules. The one real
   asymmetry: relay keeps the last reply verbatim (its § 9), `revive.md` does
   not — the reviver gets it whole from the dump and quotes the open question.
5. **Operator:** "ну что, будем догфудить? есть что сказать перед обрядом
   некромансии? :)" **Agent:** waiting the hour tests whether the transcript
   survives an idle container; `/clear` + `/revive` right away tests only the
   skill. The hint may not show, since `env` is likely read at process start.
   Things to check in the revived report: transcript found on disk or via
   `list_events`; session c98e9ad6 picked; the keepalive ban recorded as scoped
   to that session; State (branch, PR, c92b3959) right.
6. **Operator:** "а кинь мне на всякий случай дамп транскрипта для скачивания,
   чтобы, если не сработало, я мог его следующей сессии вручную дать" **Agent:**
   sent the raw `.jsonl` (3.2 MB) and the `--turns` dump (20 KB), with
   instructions to drop the `.jsonl` into
   `~/.claude/projects/-home-user-muthur/` and run `/revive` if the file is
   lost.

## Intent

A way back to a session whose cache went cold that costs nothing unless someone
comes back — the alternative to `/relay park` paying up front. Ruled out: making
the operator supply a session id.

## Decisions

- **Bare `/revive` finds the predecessor itself** — over hints that carry the
  id, because a session may die without telling anyone its id. `/clear` makes
  the transcripts a chain, so the newest uncovered one on the branch is it.
- **`Covers: <id> through <timestamp>` lines** mark how far each transcript has
  been read, so a later revive continues past the mark rather than from zero.
- **One `revive.md`, one set of sections** — over relay's numbered
  `relay-<N>.md`; each revive edits in what lies past the marks.
- **The summary format lives in `.claude/skills/relay/summary.md`**, shared by
  relay and revive.
- **Flag name `MUTHUR_EXPERIMENTAL_REVIVE=on`**; it gates only the hints (the
  cold-cache stop and the keepalive's last wake), never the skill itself.

## Errors and dead ends

- `session-qa.py --call` crashed on a record whose `message` is a string; fixed
  in c48dde31.

## State

- **Branch** `claude/revive-stale-sessions-uhb7jc`, pushed; head c92b3959 before
  this file's commit.
- **PR** [#281](https://github.com/vzakharov/muthur/pull/281), open, draft,
  mergeable clean, titled "feat: /revive, rebuilding a cold session from its
  transcript"; a `Proposed squash body:` comment is posted.
- **Plan** `docs/plans/revive-stale-sessions.completed.md`.
- **Estimates** — c98e9ad6: 5 h senior developer ("transcript drill-down and
  predecessor discovery over an undocumented record shape, plus flag-gated
  changes in two hooks with tests") + 3 h senior prompter ("a new skill
  procedure and a summary format shared with relay need judgement of what a
  fresh agent must be told"). fc0a4861 (the first reviver): see its own row in
  the ledger.
- **Dogfood result so far:** the transcript survived `/clear` on the same
  container and `--predecessors` found exactly c98e9ad6 with no id given.

## Pointers

- `.claude/skills/revive/SKILL.md`, `.claude/skills/relay/summary.md`,
  `scripts/session-qa.py` (`--predecessors`, `--turns`, `--turn`, `--call`).
- `.claude/cold-cache/` and `.claude/keepalive/` — the flag-gated hints.
- `docs/remove-before-merging/revive/` — each covered session's conversation,
  dumped verbatim.
- Transcripts: c98e9ad6-c14c-569d-83f5-b81b62d5329a (predecessor),
  fc0a4861-1438-4396-913e-8de82cd8de85 (first reviver), both under
  `~/.claude/projects/-home-user-muthur/`.

## Next step

Wait for the operator's verdict on the dogfood run. Still unverified: whether
the cold-cache hint appears with the flag set.

Covers: c98e9ad6-c14c-569d-83f5-b81b62d5329a through 2026-12-02T09:14:17.582Z
Covers: fc0a4861-1438-4396-913e-8de82cd8de85 through 2026-12-02T09:48:41.055Z

# Revive: claude/revive-stale-sessions-uhb7jc

## Standing constraints

- "keepalive при этом, конкретно в этом случае, не запускай, чтобы раньше можно
  было проверить" — scoped to session c98e9ad6 only, so its cache would go cold
  for the dogfood test. The first reviver fc0a4861 ran it, was asked why, and
  stopped it on "да, я хочу остудить" to cool that session too. Each ban was
  per-session, for a dogfood round; a session not told otherwise runs it.
- Dumps of the conversation on the public branch: "это норм".
- The reviver's reading budget: "пусть будет 20000, это примерно 10 страниц
  текста" — characters.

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

Session fc0a4861, the first reviver (`/revive`, bare):

7. **Agent:** found c98e9ad6 with no id, wrote `revive.md` (f49ee72b), reported
   the dogfood checks passed; unverified: artifact-comment shape, the cold-cache
   hint.
8. **Operator:** "есть чувство "продолжения того же self"?" and whether the dump
   is committed and the next revive economical. **Agent:** "скорее «прочитал
   свой дневник», чем «проснулся»"; the dump was in gitignored `tmp/`; proposed
   editing `revive.md` in place instead of whole rewrites.
9. **Operator:** asked for a probe artifact to comment on; "целиком, конечно, не
   надо (за исключением случаев когда надо)"; a covered session's conversation
   going unseen is "suboptimal". **Agent** (9df7d803): every transcript's dump
   is read, covered ones too, newest first; `Covers:` marks only how far the
   sections reach; edits in place. The probe comment "приём-приём" arrived as
   `[Artifact comment sent to Claude]`.
10. **Operator:** "хорошо бы" to compressing comments; "сейчас я дампа не
    вижу?"; old dumps kept in time-sorted parts, not cut; 100 KB too much.
    **Agent** (4009c32c): dumps committed to
    `docs/remove-before-merging/revive/`, parts ≤ 20,000 chars cut between
    turns, named by session start; artifact comments compressed to text, link
    and anchor; Prettier skips the directory; noted the repo is public.
11. **Operator:** public is fine; read budget 20,000; "ты включил keepalive
    несмотря на standing constraint". **Agent** (6fd56308): budget lowered; the
    ban was read as c98e9ad6's only; offered to stop the keepalive.
12. **Operator:** "да, я хочу остудить … не сбросится ли вм-ка если он на самом
    деле остынет" — research it. **Agent:** stopped the keepalive; found the VM
    had already rebooted at 09:09:23 after ~9 idle minutes with the disk intact
    (transcript birth times predate the boot); how long a disk is kept is
    undocumented. Asked the operator to run `uptime -s` and `stat` on the
    transcripts before `/clear` next time. The "out of disk, memory or time"
    banner was its own doing — reading the session-resources doc page shows it.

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
- **A reviver reads every transcript's dump, covered ones included**, newest
  parts first up to ~20,000 chars; `Covers:` says how far the sections reach,
  not what is left to read.
- **`revive.md` is edited in place**, rewritten whole only when its structure
  changes (a side file split off or folded back).
- **Dumps are committed** under `docs/remove-before-merging/revive/`, parts ≤
  20,000 chars, so they outlive the container and the operator can see them;
  `/finalize` sweeps them.
- **Artifact comments are compressed** to text, artifact/thread link and anchor;
  mid-turn they arrive as an ordinary operator message.

## Errors and dead ends

- `session-qa.py --call` crashed on a record whose `message` is a string; fixed
  in c48dde31.
- **Open: after `/clear`, c98e9ad6's `.jsonl` also holds fc0a4861's records** —
  333 of them, carrying `sessionId` fc0a4861. So `--predecessors` reports
  c98e9ad6's last timestamp as 09:48 rather than its own end, and its dump
  repeats fc0a4861's turns 1–9 as its turns 7–15. Found by the second reviver;
  the fix is to keep only records whose `sessionId` matches the file.

## State

- **Branch** `claude/revive-stale-sessions-uhb7jc`, pushed; head 6fd56308 before
  the second revive's commit.
- **PR** [#281](https://github.com/vzakharov/muthur/pull/281), open, draft,
  mergeable clean, titled "feat: /revive, rebuilding a cold session from its
  transcript"; a `Proposed squash body:` comment is posted.
- **Plan** `docs/plans/revive-stale-sessions.completed.md`.
- **Estimates** — c98e9ad6: 5 h senior developer ("transcript drill-down and
  predecessor discovery over an undocumented record shape, plus flag-gated
  changes in two hooks with tests") + 3 h senior prompter ("a new skill
  procedure and a summary format shared with relay need judgement of what a
  fresh agent must be told"). fc0a4861 (the first reviver) and 6c0b50d0 (the
  second): their own rows in the ledger.
- **Dogfood round 1:** the transcript survived `/clear` on the same container
  and `--predecessors` found exactly c98e9ad6 with no id given.
- **Dogfood round 2** (fc0a4861 left cold from 09:48): the VM rebooted at
  11:31:41, ~1 h 43 min later, and the disk survived — both transcripts keep
  their 08:34 and 09:14 birth times. `--predecessors` listed both sessions; the
  uncovered fc0a4861 was the predecessor. Not yet seen: a disk actually lost.
- **Squash proposal** on the PR still describes the behaviour before 9df7d803.

## Pointers

- `.claude/skills/revive/SKILL.md`, `.claude/skills/relay/summary.md`,
  `scripts/session-qa.py` (`--predecessors`, `--turns`, `--turn`, `--call`).
- `.claude/cold-cache/` and `.claude/keepalive/` — the flag-gated hints.
- `docs/remove-before-merging/revive/` — each covered session's conversation,
  dumped verbatim.
- Transcripts: c98e9ad6-c14c-569d-83f5-b81b62d5329a (the original session),
  fc0a4861-1438-4396-913e-8de82cd8de85 (first reviver),
  6c0b50d0-bbe9-4fb2-ab2f-fce74d9d522f (second reviver), all under
  `~/.claude/projects/-home-user-muthur/`.

## Next step

Ask whether to fix the mirrored records (filter by `sessionId` in
`session-qa.py`, with a test, then re-dump). Still unverified: whether the
cold-cache hint appears with the flag set.

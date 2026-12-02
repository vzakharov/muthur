# Relay 1 — `claude/dispatch-skip-tmp-worktrees`

## Standing constraints

- "Hold the PR for Vova's word: /finalize without and merge." — do not merge PR
  #283 until the operator says so.

## The conversation

1. **Task (dispatched into the session as a background task event, the session's
   opening assignment):** fix `.claude/hooks/dispatch.sh` sending hooks into a
   worktree under the anchor's own `tmp/` (the downstream rc-desk's
   `tmp/desks/<slug>`), which split keepalive's per-session state (watcher lock,
   mail) between the anchor and the worktree and lost desk letters downstream.
   Verified fix: `case "$top" in "$anchor_top"/tmp/*) top="" ;; esac` after
   `anchor_top`, plus a header paragraph. "Check it against this repo's code
   first (dispatch.sh, keepalive, memo hook, rc-desk skill) rather than taking
   it on faith, then land it the way this repo lands infra. Hold the PR for
   Vova's word: /finalize without and merge."
   - Agent: routed rung 1 → `/task` → planless `/go`. Confirmed the bug against
     `keepalive.py:326` and `dispatch.sh` (rc-desk and memo hook are not in this
     repo — downstream only). Landed fix + test, ran `/polish` twice, opened PR
     #283, posted the squash proposal, ran `/finalize` (no merge): vet green, PR
     marked ready, artifacts swept, attestation posted. Reported to Vova in
     Russian, ending «Сливать — «мерджи».» (verbatim in Last agent turn)

## Intent

Land the dispatcher exception in the template so adopters get it; merge only on
Vova's explicit word.

## Decisions

- **Planless** — one line plus a test; every file was nameable up front.
- **Generic example in the comment** — "a desk at `tmp/desks/<slug>`, say"
  instead of "the rc-desk's", because the rc-desk lives downstream and an
  adopter of the template would find nothing by that name (raised by the first
  polish subagent).
- **Re-ran vet on the post-sweep head** so the attestation names the final head
  a4c1eda directly.

## Errors and dead ends

- `gh api .../pulls/283/ccr/ready_for_review` returned 404 for POST and PUT;
  `gh pr ready 283` worked.

## State

- Branch `claude/dispatch-skip-tmp-worktrees`, PR #283 open, **ready** (not
  draft), not merged. Attested head a4c1eda against `main` @ 3d5fa63.
- This relay file re-adds `docs/remove-before-merging/` past the attested head,
  so a merge needs the tree swept again — `/merge` routes a moved head back
  through `/finalize`, which does it.
- No CI runs on PRs in this repo; `/test-on-gh` is a stub.
- Estimate: 2 h senior developer — the whole task was done here.
- Nothing running: keepalive watcher finished; no subscriptions.

### Watches

## Pointers

- `.claude/hooks/dispatch.sh` — the fix (line with `"$anchor_top"/tmp/*`) and
  its header paragraph.
- `scripts/test_dispatch.py` —
  `test_worktree_under_the_anchors_tmp_runs_from_the_anchor`.
- `.claude/skills/update-muthur/catalog/g4-remote-plumbing.md` — catalog entry
  naming the exception.
- PR: https://github.com/vzakharov/muthur/pull/283 (squash proposal and
  attestation are comments there).
- Session transcript: https://claude.ai/code/session_01DaohkDmG4HpxskAzeVftMg

## Next step

Wait for the operator. On their word to merge, `/merge` (it re-finalizes the
moved head, sweeping this file, then merges).

## Last agent turn

The agent's last turn before the relay, verbatim, appended by
`scripts/relay-last-reply.py`. It includes the turn's interim messages, usually
unneeded but harmless; the reply proper is usually its last paragraphs.

```text
Это запрос на изменение кода — первая ступень лестницы, значит `/task`.

Задача слишком мелкая, чтобы отдавать её другой модели, — делаю сам.

Без фикса прогон показал 9 тестов: stash убрал и сам тест. Проверю новый тест против старого dispatch.sh отдельно.

Новый тест падает на старом dispatch.sh и проходит с фиксом. Ставлю оценку и коммичу.

Step 3: `/polish`.

Step 4: `/pr`.

Пишу предложение squash-сообщения для PR #283.

Next is `/finalize`, run without `and merge`, as the task asked.

Шаг 1, vet.

Vet зелёный, а `main` с момента ответвления не сдвинулся, так что слияние базы ничего не принесёт. Дальше шаги 3–4.

Вова, фикс готов и ждёт твоего слова. PR #283 переведён в ready, но не слит:

https://github.com/vzakharov/muthur/pull/283

**Причина.** `.claude/hooks/dispatch.sh` отправлял хук в любой worktree того же репозитория, где оказался `cwd`, даже если этот worktree лежит в `tmp/` якоря. keepalive при этом держит lock и почту в `$CLAUDE_PROJECT_DIR/tmp/keepalive/`. Получалось, что сторож запущен из якоря, а хуки ищут его следы в worktree. Это видно в коде этого репо: `keepalive.py:326` и логика переадресации в `dispatch.sh`. rc-desk и memo-хука здесь нет, они живут downstream, но keepalive-часть была сломана и у нас.

**Фикс.** Одна строка `case "$top" in "$anchor_top"/tmp/*) top="" ;; esac` и абзац в шапке файла. В шапке пример обобщён до «a desk at `tmp/desks/<slug>`», без имени rc-desk: адоптер шаблона по этому имени ничего не найдёт. Worktree в других местах, например `.claude/worktrees/…`, по-прежнему запускают хуки своей ветки.

**Проверка.**
- В `scripts/test_dispatch.py` добавлен тест. На старом `dispatch.sh` он падает, с фиксом проходит.
- `./scripts/vet.sh` зелёный на финальной голове a4c1eda.
- CI в репо нет, поэтому аттестация в PR — единственная запись о проверке.
- Живой сценарий с rc-desk здесь не воспроизвести. Он проверен только у вас downstream, и в чек-листе PR этот пункт не отмечен.

`main` с начала работы не сдвинулся (3d5fa63 "fix: relay's Next-step citation…" на момент проверки). Предложение squash-сообщения висит комментарием в PR. Сливать — «мерджи».
```

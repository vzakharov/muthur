#!/usr/bin/env python3
"""Drives the hook as the harness does — a payload on stdin, a transcript on
disk — and the watcher as the agent's background Bash call does. The period
knob stands in for the hour, so a watcher exits at once.

Run by path (`python3 .claude/keepalive/test_keepalive.py`), as
`scripts/vet.sh` does.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Dict, Optional

HERE = Path(__file__).resolve().parent
HOOK = HERE / "hooks" / "keepalive.py"
# The ledger's directory, for its test's record builders.
sys.path.insert(0, str(HERE.parent / "costs"))
sys.path.insert(0, str(HERE / "hooks"))

from test_restart import opening, response

import keepalive


class HookCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.transcript = self.root / "transcript.jsonl"
        self.state = self.root / "tmp" / "keepalive"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def session(self, ago: float, ttl: str = "1h") -> None:
        records = (opening(ttl=ttl), response("last", ago=ago, read=100_000, write=1_000, ttl=ttl))
        self.transcript.write_text("".join(json.dumps(r) + "\n" for r in records))

    def knob(self, seconds: float) -> None:
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "period").write_text(str(seconds))

    def data(self) -> Dict[str, object]:
        return json.loads((self.state / "sess.json").read_text())

    def env(self, extra: Optional[Dict[str, str]]) -> Dict[str, str]:
        path = f"{self.root / 'bin'}:/usr/bin:/bin"
        return {"PATH": path, "CLAUDE_PROJECT_DIR": str(self.root), **(extra or {})}

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    def commit(self) -> str:
        if not (self.root / ".git").exists():
            self.git("init", "-q")
        self.git("commit", "-q", "--allow-empty", "-m", "c")
        return self.git("rev-parse", "HEAD")

    def pr(self, state: str, tip: str, code: int = 0) -> None:
        """A `gh` on PATH answering `gh pr view` with this PR, or failing."""
        bin = self.root / "bin"
        bin.mkdir(exist_ok=True)
        answer = json.dumps({"state": state, "headRefOid": tip})
        (bin / "gh").write_text(f"#!/bin/sh\necho '{answer}'\nexit {code}\n")
        (bin / "gh").chmod(0o755)

    def start_watcher(self, env: Optional[Dict[str, str]] = None) -> "subprocess.Popen[str]":
        return subprocess.Popen(
            [sys.executable, str(HOOK), "watch", "sess", str(self.transcript)],
            stderr=subprocess.PIPE,
            text=True,
            env=self.env(env),
        )

    def await_lock(self, by: float) -> None:
        """Returns once a started watcher holds its lock — the state file is
        written under it — failing at `by`."""
        while not (self.state / "sess.json").exists():
            self.assertLess(time.time(), by)
            time.sleep(0.05)

    def running_watcher(self) -> "subprocess.Popen[str]":
        """A watcher a minute from its wake, past taking its lock."""
        self.knob(60)
        watcher = self.start_watcher()
        self.await_lock(time.time() + 10)
        return watcher

    def wake(self) -> None:
        """One watcher run to its exit, as the knob at 0 makes it."""
        self.knob(0)
        proc = self.start_watcher()
        proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 0)

    def prompt(self, text: str = "carry on", env: Optional[Dict[str, str]] = None) -> "tuple[str, str]":
        """The hook's additional context, or "" when it adds none, and its stderr."""
        body = {
            "hook_event_name": "UserPromptSubmit",
            "prompt": text,
            "session_id": "sess",
            "transcript_path": str(self.transcript),
        }
        proc = subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps(body),
            capture_output=True,
            text=True,
            env=self.env(env),
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0)
        if not proc.stdout:
            return "", proc.stderr
        return json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"], proc.stderr

    def notice(self) -> str:
        """The prompt a wake reaches `UserPromptSubmit` with."""
        return f"Background command \"{keepalive.TASK}\" completed (exit code 0)"


class WhenAnOperatorPromptArrives(HookCase):
    def test_the_agent_is_told_to_start_the_watcher_unless_told_to_stop(self) -> None:
        out, _ = self.prompt()
        self.assertIn("As this turn's first action, start the cache keepalive's watcher", out)
        self.assertIn(f"{HOOK} watch sess {self.transcript}", out)
        self.assertIn("Skip it when the operator's message asks to stop the keepalive", out)
        self.assertIn("or when the operator's message asks to park the session", out)
        self.assertIn("then run `/relay park`", out)

    def test_a_running_watcher_is_left_to_the_agent_to_stop(self) -> None:
        self.session(ago=1)
        watcher = self.running_watcher()
        try:
            out, _ = self.prompt()
            self.assertIn("watcher is running", out)
            self.assertIn("TaskStop", out)
            self.assertIn("asks to stop the keepalive", out)
            self.assertIn("asks to park the session", out)
        finally:
            watcher.kill()
            watcher.communicate()

    def test_a_killed_watcher_no_longer_counts(self) -> None:
        self.session(ago=1)
        watcher = self.running_watcher()
        watcher.kill()
        watcher.communicate()
        out, _ = self.prompt()
        self.assertIn("As this turn's first action, start the cache keepalive's watcher", out)

    def test_a_second_watcher_leaves_the_first_one_running(self) -> None:
        self.session(ago=1)
        first = self.running_watcher()
        try:
            second = self.start_watcher()
            second.communicate(timeout=10)
            self.assertEqual(second.returncode, 0)
            self.assertIsNone(first.poll())
            self.assertIn("watcher is running", self.prompt()[0])
        finally:
            first.kill()
            first.communicate()

    def test_it_starts_a_new_idle_spell(self) -> None:
        self.session(ago=1)
        renewals = {"MUTHUR_CACHE_KEEPALIVE_RENEWALS": "5"}
        for _ in range(3):
            self.wake()
            self.prompt(self.notice(), renewals)
        self.prompt(env=renewals)
        self.wake()
        self.assertIn("renewal 1 of 5", self.prompt(self.notice(), renewals)[0])


class WhenTheWatcherWakesTheSession(HookCase):
    def test_by_default_the_first_wake_parks_the_session(self) -> None:
        self.session(ago=1)
        self.wake()
        out, _ = self.prompt(self.notice())
        self.assertIn("last wake (0 renewals spent)", out)
        self.assertIn("so run `/relay park`", out)
        self.assertIn("Do not start the watcher again", out)

    def test_a_renewal_asks_for_one_line_with_the_way_out_and_a_new_watcher(self) -> None:
        self.session(ago=1)
        self.wake()
        self.assertEqual((self.data()["wakes"], self.data()["fired"]), (1, True))
        out, _ = self.prompt(self.notice(), {"MUTHUR_CACHE_KEEPALIVE_RENEWALS": "5"})
        self.assertIn("renewal 1 of 5", out)
        self.assertIn("one line and nothing else", out)
        self.assertIn("plain words, no command names", out)
        self.assertIn("a word to park the session", out)
        self.assertIn("a word to just stop", out)
        self.assertIn("start the cache keepalive's watcher", out)

    def test_the_wake_after_the_last_renewal_parks_the_session(self) -> None:
        self.session(ago=1)
        renewals = {"MUTHUR_CACHE_KEEPALIVE_RENEWALS": "2"}
        for renewal in range(1, 3):
            self.wake()
            self.assertIn(f"renewal {renewal} of 2", self.prompt(self.notice(), renewals)[0])
        self.wake()
        out, _ = self.prompt(self.notice(), renewals)
        self.assertIn("last wake (2 renewals spent)", out)
        self.assertIn("Do not start the watcher again", out)

    def test_under_the_experimental_revive_the_last_wake_points_at_it_and_commits_nothing(self) -> None:
        self.session(ago=1)
        self.wake()
        out, _ = self.prompt(self.notice(), {"MUTHUR_EXPERIMENTAL_REVIVE": "on"})
        self.assertIn("last wake (0 renewals spent)", out)
        self.assertIn("expires in about 5 minutes", out)
        self.assertIn("`/clear, then /revive`", out)
        self.assertIn("Do not park it and do not start the watcher again", out)
        self.assertNotIn("/relay park", out)

    @unittest.skipUnless((HERE.parent / "cold-cache").is_dir(), "no cold-cache guard in this tree")
    def test_the_way_back_is_the_cold_cache_guards_own(self) -> None:
        sys.path.insert(0, str(HERE.parent / "cold-cache" / "hooks"))
        import cold_cache

        self.assertEqual(keepalive.REVIVE, cold_cache.REVIVE)


class WhenTheBranchsPrHasLanded(HookCase):
    def test_no_watcher_is_asked_for(self) -> None:
        for state in ("MERGED", "CLOSED"):
            with self.subTest(state=state):
                self.pr(state, self.commit())
                self.assertEqual(self.prompt(), ("", ""))

    def test_a_wake_neither_parks_nor_renews(self) -> None:
        self.session(ago=1)
        self.pr("MERGED", self.commit())
        for renewals in ("0", "5"):
            with self.subTest(renewals=renewals):
                self.wake()
                out, _ = self.prompt(self.notice(), {"MUTHUR_CACHE_KEEPALIVE_RENEWALS": renewals})
                self.assertIn("neither parks the session nor starts a watcher", out)
                self.assertNotIn("/relay park", out)
                self.assertNotIn(str(HOOK), out)

    def test_the_answer_is_remembered_for_that_commit(self) -> None:
        self.pr("MERGED", self.commit())
        self.prompt()
        self.pr("OPEN", "", code=1)
        self.assertEqual(self.prompt(), ("", ""))

    def test_commits_past_the_pr_keep_the_branch_live(self) -> None:
        tip = self.commit()
        self.commit()
        self.pr("MERGED", tip)
        self.assertIn("start the cache keepalive's watcher", self.prompt()[0])

    def test_an_open_pr_or_a_failing_gh_keeps_the_branch_live(self) -> None:
        head = self.commit()
        for state, code in (("OPEN", 0), ("MERGED", 1)):
            with self.subTest(state=state, code=code):
                self.pr(state, head, code)
                self.assertIn("start the cache keepalive's watcher", self.prompt()[0])


class TheDeadline(HookCase):
    def test_a_one_hour_cache_is_woken_lead_seconds_before_expiry(self) -> None:
        self.session(ago=10)
        due = keepalive.deadline(self.transcript, 300)
        assert due is not None
        self.assertAlmostEqual(due, time.time() - 10 + 3600 - 300, delta=5)

    def test_a_response_another_session_wrote_into_this_file_sets_it(self) -> None:
        # After `/clear` and a resume, the cleared session's file carries the
        # next session's records under its own `sessionId`.
        self.session(ago=5 * 3600)
        with self.transcript.open("a") as f:
            f.write(json.dumps({**response("theirs", ago=10, read=100_000), "sessionId": "next"}) + "\n")
        due = keepalive.deadline(self.transcript, 300)
        assert due is not None
        self.assertAlmostEqual(due, time.time() - 10 + 3600 - 300, delta=5)

    def test_a_five_minute_cache_is_left_alone(self) -> None:
        self.session(ago=1, ttl="5m")
        self.assertIsNone(keepalive.deadline(self.transcript, 300))

    def test_a_session_with_no_transcript_yet_is_left_alone(self) -> None:
        self.assertIsNone(keepalive.deadline(self.transcript, 300))

    def test_a_response_written_after_the_watcher_starts_replaces_its_deadline(self) -> None:
        # A lead of an hour less two seconds makes the first response due in
        # two; the five-minute one written next leaves nothing due, so a
        # watcher alive past the first deadline read the second.
        self.session(ago=0)
        due = time.time() + 2
        watcher = self.start_watcher({"MUTHUR_CACHE_KEEPALIVE_LEAD": "3598"})
        try:
            self.await_lock(due)
            self.session(ago=0, ttl="5m")
            time.sleep(max(0.0, due - time.time()) + 1.5)
            self.assertIsNone(watcher.poll())
        finally:
            watcher.kill()
            watcher.communicate()


class TheSwitches(HookCase):
    def test_the_off_switch_says_nothing(self) -> None:
        self.assertEqual(self.prompt(env={"MUTHUR_CACHE_KEEPALIVE": "off"}), ("", ""))

    def test_a_malformed_setting_says_why(self) -> None:
        for raw in ("five", "-1"):
            out, err = self.prompt(env={"MUTHUR_CACHE_KEEPALIVE_RENEWALS": raw})
            self.assertEqual(out, "")
            self.assertIn("MUTHUR_CACHE_KEEPALIVE_RENEWALS", err)


if __name__ == "__main__":
    unittest.main()

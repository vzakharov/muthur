#!/usr/bin/env python3
"""Tests for which transcript records `session-qa.py` prints, and that the
envelope pattern it reads typed commands with is the cost ledger's own.

The transcripts are built from the record shapes the client writes: a prompt that
starts a turn is a `user` record with `origin.kind == "human"`, one sent mid-turn
a `queued_command` attachment, a subagent's hand-back the same attachment from a
`peer`.

Run by path, as `scripts/check-muthur.sh` does — see the note there on why never
through `unittest discover`.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import List, Optional

SCRIPT = Path(__file__).resolve().parent / "session-qa.py"
COSTS = Path(__file__).resolve().parents[1] / ".claude" / "costs"
MODEL = "claude-sonnet-5-5"


def prompt(text: object, stamp: str = "2026-10-01T10:00:00.000Z", **extra: object) -> dict:
    return {
        "type": "user",
        "timestamp": stamp,
        "origin": {"kind": "human"},
        "message": {"role": "user", "content": text},
        **extra,
    }


def mid_turn(text: str, stamp: str = "2026-10-01T10:05:00.000Z", origin: str = "human") -> dict:
    return {
        "type": "attachment",
        "timestamp": stamp,
        "attachment": {"type": "queued_command", "prompt": text, "origin": {"kind": origin}},
    }


def said(*blocks: dict, stamp: str = "2026-10-01T10:00:30.000Z", model: str = MODEL, **extra: object) -> list:
    """One response, as the client writes it: a record per block."""
    return [
        {"type": "assistant", "timestamp": stamp, "message": {"model": model, "content": [block]}, **extra}
        for block in blocks
    ]


def text(value: str) -> dict:
    return {"type": "text", "text": value}


def tool_use(name: str, *, call_id: str = "t", **tool_input: object) -> dict:
    return {"type": "tool_use", "id": call_id, "name": name, "input": tool_input}


def tool_result(call_id: str, content: object) -> dict:
    return {
        "type": "user",
        "timestamp": "2026-10-01T10:00:40.000Z",
        "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": call_id, "content": content}]},
    }


TOOL_RESULT = tool_result("t", "SECRET-OUTPUT")
SKILL_BODY = {
    "type": "user",
    "isMeta": True,
    "timestamp": "2026-10-01T10:00:20.000Z",
    "message": {"role": "user", "content": [{"type": "text", "text": "SKILL-BODY"}]},
}
WAKE = {
    "type": "user",
    "timestamp": "2026-10-01T10:30:00.000Z",
    "origin": {"kind": "task-notification"},
    "message": {"role": "user", "content": "<task-notification>Cache keepalive WAKE</task-notification>"},
}


class QaTestCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.transcript = self.dir / "session.jsonl"

    def write(self, *records: object, tail: str = "") -> None:
        lines = [json.dumps(r) + "\n" for item in records for r in (item if isinstance(item, list) else [item])]
        self.transcript.write_text("".join(lines) + tail)

    def run_script(self, *args: str, cwd: Optional[Path] = None, env: Optional[dict] = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
            cwd=cwd,
            env=env,
            check=False,
        )

    def output(self, *args: str, cwd: Optional[Path] = None) -> str:
        result = self.run_script("--transcript", str(self.transcript), *args, cwd=cwd)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def headings(self, out: str) -> List[str]:
        return [line.split(" ", 2)[1] for line in out.splitlines() if line.startswith("## ")]


class WhatIsPrinted(QaTestCase):
    def test_questions_and_answers_in_order_with_their_timestamps(self) -> None:
        self.write(
            prompt("first question"),
            said(text("first answer")),
            mid_turn("sent while it worked"),
            prompt("second question", stamp="2026-10-01T11:00:00.000Z"),
        )
        self.assertEqual(
            self.output(),
            "## Q 2026-10-01T10:00:00.000Z\n\nfirst question\n\n"
            "## A 2026-10-01T10:00:30.000Z\n\nfirst answer\n\n"
            "## Q 2026-10-01T10:05:00.000Z\n\nsent while it worked\n\n"
            "## Q 2026-10-01T11:00:00.000Z\n\nsecond question\n\n",
        )

    def test_what_is_not_a_question_or_an_answer_stays_out(self) -> None:
        self.write(
            prompt("the question"),
            SKILL_BODY,
            said({"type": "thinking", "thinking": "THOUGHT"}, text("the answer"), tool_use("Bash", command="ls")),
            TOOL_RESULT,
            WAKE,
            mid_turn("a subagent's report", origin="peer"),
            said(text("A SUBAGENT SAYS"), isSidechain=True),
            prompt("a subagent's prompt", isSidechain=True),
            said(text("No response requested."), model="<synthetic>"),
        )
        out = self.output()
        self.assertEqual(self.headings(out), ["Q", "A"])
        for left_out in ("SKILL-BODY", "THOUGHT", "SECRET-OUTPUT", "WAKE", "subagent", "SUBAGENT", "No response", "ls"):
            self.assertNotIn(left_out, out)

    def test_a_typed_command_is_unwrapped_from_its_envelope(self) -> None:
        envelope = (
            "<command-message>go</command-message>\n<command-name>/go</command-name>\n"
            "<command-args>claude/x-1</command-args>"
        )
        bare = "<command-message>polish</command-message>\n<command-name>/polish</command-name>"
        self.write(prompt(envelope), prompt(bare))
        self.assertEqual(
            [line for line in self.output().splitlines() if line.startswith("/")],
            ["/go claude/x-1", "/polish"],
        )

    def test_a_message_with_an_image_prints_its_text(self) -> None:
        blocks = [text("the cover"), {"type": "image", "source": {"type": "base64", "data": "AAAA"}}]
        self.write(prompt(blocks), prompt([{"type": "image", "source": {"type": "base64", "data": "AAAA"}}]))
        out = self.output()
        self.assertIn("the cover", out)
        self.assertIn("(no text)", out)

    def test_an_answer_keeps_its_text_blocks_apart_with_tool_lines_between(self) -> None:
        self.write(
            prompt("q"),
            said(text("Checking."), tool_use("Bash", command="git  log\n--oneline"), text("Done.")),
        )
        self.assertNotIn("Bash", self.output())
        out = self.output("--tools")
        self.assertEqual(self.headings(out), ["Q", "A", "A"])
        self.assertLess(out.index("Checking."), out.index("- Bash: git log --oneline"))
        self.assertLess(out.index("- Bash: git log --oneline"), out.index("Done."))

    def test_a_tool_line_names_the_tool_alone_when_it_has_nothing_to_show(self) -> None:
        self.write(said(tool_use("ExitPlanMode"), tool_use("Read", file_path="/a/b.py")))
        self.assertEqual(self.output("--tools").split(), ["-", "ExitPlanMode", "-", "Read:", "/a/b.py"])

    def test_the_next_sessions_records_in_a_cleared_sessions_file_stay_out(self) -> None:
        self.write(
            prompt("mine", sessionId="session"),
            said(text("my answer"), sessionId="session"),
            prompt("/revive", sessionId="next", stamp="2026-10-01T11:00:00.000Z"),
            said(text("THE NEXT SESSION SAYS"), sessionId="next", stamp="2026-10-01T11:00:30.000Z"),
        )
        out = self.output()
        self.assertEqual(self.headings(out), ["Q", "A"])
        self.assertNotIn("NEXT", out)
        self.assertNotIn("/revive", out)

    def test_a_half_written_last_line_is_passed_over(self) -> None:
        self.write(prompt("q"), said(text("a")), tail='{"type": "assistant", "message": {"mod')
        self.assertEqual(self.headings(self.output()), ["Q", "A"])


class Since(QaTestCase):
    def repo_with_commit_at(self, when: str) -> Path:
        repo = self.dir / "repo"
        repo.mkdir()
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
            "GIT_AUTHOR_DATE": when,
            "GIT_COMMITTER_DATE": when,
        }
        for command in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "floor"]):
            subprocess.run(["git", *command], cwd=repo, env=env, check=True, capture_output=True)
        return repo

    def test_starts_at_the_commits_committer_time(self) -> None:
        repo = self.repo_with_commit_at("2026-10-01T10:03:00+00:00")
        self.write(
            prompt("before"),
            said(text("answer before")),
            mid_turn("after"),
            said(text("answer after"), stamp="2026-10-01T10:06:00.000Z"),
        )
        out = self.output("--since", "HEAD", cwd=repo)
        self.assertEqual(self.headings(out), ["Q", "A"])
        self.assertNotIn("before", out)
        self.assertIn("answer after", out)

    def test_an_unknown_commit_fails_loudly(self) -> None:
        repo = self.repo_with_commit_at("2026-10-01T10:03:00+00:00")
        self.write(prompt("q"))
        result = self.run_script("--transcript", str(self.transcript), "--since", "nosuchcommit", cwd=repo)
        self.assertEqual(result.returncode, 1)
        self.assertIn("nosuchcommit", result.stderr)
        self.assertEqual(result.stdout, "")


def artifact(text_: str, stamp: str = "2026-10-01T12:00:00.000Z") -> dict:
    return {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": text_}}


class Dump(QaTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.transcript = self.dir / "abcdef0123-session.jsonl"
        self.out = self.dir / "dumps"
        self.write(
            prompt("one " + "x" * 50, stamp="2026-10-01T10:00:00.000Z"),
            prompt("two " + "y" * 50, stamp="2026-10-01T10:05:00.000Z"),
            prompt("three " + "z" * 50, stamp="2026-10-01T10:10:00.000Z"),
        )

    def parts(self) -> List[str]:
        return sorted(p.name for p in self.out.iterdir())

    def test_a_session_that_fits_is_one_part_named_by_its_start(self) -> None:
        self.output("--dump", str(self.out))
        self.assertEqual(self.parts(), ["2026-10-01T10-00-abcdef01.md"])
        body = (self.out / "2026-10-01T10-00-abcdef01.md").read_text()
        self.assertTrue(body.startswith("<!-- session abcdef0123-session · part 1 of 1 -->"))
        self.assertEqual(body.count("# Turn "), 3)

    def test_parts_are_cut_between_turns_and_a_redump_replaces_them(self) -> None:
        printed = self.output("--dump", str(self.out), "--part-chars", "260")
        names = self.parts()
        self.assertEqual(names, ["2026-10-01T10-00-abcdef01-1.md", "2026-10-01T10-00-abcdef01-2.md"])
        self.assertEqual(len(printed.splitlines()), 2)
        bodies = [(self.out / name).read_text().split("\n\n", 1)[1] for name in names]
        self.assertEqual([b.count("# Turn ") for b in bodies], [2, 1])
        self.assertTrue(all(b.startswith("# Turn ") for b in bodies))
        self.output("--dump", str(self.out))
        self.assertEqual(self.parts(), ["2026-10-01T10-00-abcdef01.md"])


class Drilling(QaTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.write(
            prompt("first"),
            said(text("looking"), tool_use("Bash", call_id="toolu_1", command="git log"), tool_use("Read", call_id="toolu_2", file_path="/a")),
            tool_result("toolu_1", "THE LOG"),
            tool_result("toolu_2", [{"type": "text", "text": "THE FILE"}]),
            prompt("second", stamp="2026-10-01T11:00:00.000Z"),
            said(text("done"), stamp="2026-10-01T11:00:30.000Z"),
        )

    def test_turns_open_with_their_tool_call_counts(self) -> None:
        out = self.output("--turns")
        self.assertEqual(
            [line for line in out.splitlines() if line.startswith("# ")],
            ["# Turn 1 · 2 tool calls", "# Turn 2 · 0 tool calls"],
        )
        self.assertNotIn("git log", out)

    def test_one_turn_alone_with_its_calls_ids(self) -> None:
        out = self.output("--turn", "1")
        self.assertIn("- Bash [toolu_1]: git log", out)
        self.assertIn("- Read [toolu_2]: /a", out)
        self.assertNotIn("second", out)

    def test_one_call_in_full(self) -> None:
        out = self.output("--call", "toolu_2")
        self.assertIn("## Call Read toolu_2", out)
        self.assertIn('"file_path": "/a"', out)
        self.assertIn("THE FILE", out)
        self.assertNotIn("THE LOG", out)

    def test_an_unknown_call_fails_loudly(self) -> None:
        result = self.run_script("--transcript", str(self.transcript), "--call", "toolu_9")
        self.assertEqual(result.returncode, 1)
        self.assertIn("toolu_9", result.stderr)


DELIVERED_COMMENT = """[Artifact comment sent to Claude]
Artifact: https://claude.ai/code/artifact/abc
Comment thread: thread-1
Sent to Claude at: 2026-10-01T12:00:00Z

I sent you this comment from the artifact's comment thread. INSTRUCTIONS TO CLAUDE.
Artifact: not this one

=== BEGIN ARTIFACT COMMENT 4bbb ===
> rename this
>
> and that
=== END ARTIFACT COMMENT 4bbb ===

<comment-anchor-context source="artifact content: entry document">
Location: Probe
Selected text: the heading
Element: h1
</comment-anchor-context>

Answer this comment in its thread. MORE INSTRUCTIONS."""


class ArtifactComments(QaTestCase):
    def test_a_comment_sent_mid_turn_is_condensed_to_what_was_said_and_where(self) -> None:
        self.write(prompt("q"), mid_turn(DELIVERED_COMMENT, stamp="2026-10-01T12:00:00.000Z"))
        out = self.output("--turns")
        self.assertEqual(self.headings(out), ["Q", "C"])
        self.assertIn(
            "[Artifact comment] https://claude.ai/code/artifact/abc · thread thread-1\n"
            "On: the heading (h1)\n\nrename this\n\nand that\n",
            out,
        )
        self.assertNotIn("INSTRUCTIONS", out)

    def test_a_comment_of_unknown_shape_is_kept_whole(self) -> None:
        self.write(mid_turn("[Artifact comment sent to Claude] no quote here"))
        self.assertIn("no quote here", self.output())

    def test_a_comment_sent_from_an_artifact_is_printed_and_opens_a_turn(self) -> None:
        self.write(
            prompt("q"),
            artifact("[Artifact comment sent to Claude] line 3: rename this"),
            said(text("renamed"), stamp="2026-10-01T12:00:10.000Z"),
        )
        out = self.output("--turns")
        self.assertEqual(self.headings(out), ["Q", "C", "A"])
        self.assertIn("# Turn 2 · 0 tool calls", out)
        self.assertIn("rename this", out)

    def test_other_text_on_a_non_operator_record_stays_out(self) -> None:
        self.write(prompt("q"), artifact("a hook's context"), {**artifact("[Artifact comment] meta"), "isMeta": True})
        self.assertEqual(self.headings(self.output()), ["Q"])


class Predecessors(QaTestCase):
    def session(self, name: str, branch: str, *records: dict) -> None:
        lines = [json.dumps({**r, "gitBranch": branch}) + "\n" for r in records]
        (self.dir / f"{name}.jsonl").write_text("".join(lines))

    def test_the_others_on_the_branch_oldest_first(self) -> None:
        self.write(prompt("me"))
        self.session("newer", "feat/x", prompt("second  cold\nsession", stamp="2026-10-02T09:00:00.000Z"))
        self.session("older", "feat/x", prompt("first cold", stamp="2026-10-01T09:00:00.000Z"), prompt("again", stamp="2026-10-01T09:30:00.000Z"))
        self.session("elsewhere", "feat/y", prompt("other branch"))
        self.session("empty", "feat/x", {"type": "attachment", "timestamp": "2026-10-03T09:00:00.000Z", "attachment": {}})
        repo = self.dir / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "feat/x"], cwd=repo, check=True)
        lines = [line for line in self.output("--predecessors", cwd=repo).splitlines() if line]
        self.assertEqual([line.split()[0] for line in lines], ["older", "newer"])
        self.assertIn("2026-10-01T09:00:00.000Z → 2026-10-01T09:30:00.000Z  2 prompts", lines[0])
        self.assertIn('"second cold session"', lines[1])
        everywhere = [line for line in self.output("--predecessors", "--any-branch").splitlines() if line]
        self.assertEqual(sorted(line.split()[0] for line in everywhere), ["elsewhere", "newer", "older"])


class Failing(QaTestCase):
    def test_an_unknown_transcript(self) -> None:
        result = self.run_script("--transcript", str(self.dir / "missing.jsonl"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("transcript not found", result.stderr)

    def test_no_transcript_named_and_no_session(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
        result = self.run_script(env=env)
        self.assertEqual(result.returncode, 1)
        self.assertIn("CLAUDE_CODE_SESSION_ID", result.stderr)

    def test_the_default_is_the_sessions_transcript_under_home(self) -> None:
        project = self.dir / ".claude" / "projects" / "p"
        project.mkdir(parents=True)
        self.transcript = project / "sess-1.jsonl"
        self.write(prompt("found by id"))
        env = {**os.environ, "HOME": str(self.dir), "CLAUDE_CODE_SESSION_ID": "sess-1"}
        result = self.run_script(env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("found by id", result.stdout)


class TheCostLedgersCopies(unittest.TestCase):
    @unittest.skipUnless((COSTS / "lib" / "identity.py").is_file(), "no cost ledger in this tree")
    def test_the_pattern_is_the_ledgers_own(self) -> None:
        # Its own process: the ledger's `lib` package and `scripts/lib` share a name.
        source = "from lib.identity import COMMAND_ENVELOPE; print(COMMAND_ENVELOPE.pattern)"
        ledger = subprocess.run(
            [sys.executable, "-c", source], cwd=COSTS, capture_output=True, text=True, check=True
        ).stdout.strip()
        source = "from lib.session_transcript import COMMAND_ENVELOPE; print(COMMAND_ENVELOPE.pattern)"
        ours = subprocess.run(
            [sys.executable, "-c", source],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        self.assertEqual(ours, ledger)

    @unittest.skipUnless((COSTS / "lib" / "transcript.py").is_file(), "no cost ledger in this tree")
    def test_another_sessions_record_is_the_ledgers_own_call(self) -> None:
        cases = (
            "[({'sessionId': 'a'}, 'a'), ({'sessionId': 'b'}, 'a'), ({}, 'a'),"
            " ({'sessionId': None}, 'a'), ({'sessionId': 'b'}, None), ('line', 'a')]"
        )
        source = "from lib.MODULE import is_foreign; print([is_foreign(r, s) for r, s in " + cases + "])"
        ledger = subprocess.run(
            [sys.executable, "-c", source.replace("MODULE", "transcript")],
            cwd=COSTS,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        ours = subprocess.run(
            [sys.executable, "-c", source.replace("MODULE", "session_transcript")],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        self.assertEqual(ours, ledger)
        self.assertEqual(ours, "[False, True, False, False, False, False]")


if __name__ == "__main__":
    unittest.main()

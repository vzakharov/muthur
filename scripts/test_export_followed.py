#!/usr/bin/env python3
"""Tests for exporting a PR that follows up a merged one.

A reviewer's second round lands on the merged PR's threads, so what they guard
is that the follow-up's verdict counts it.

Run by path, as `scripts/check-muthur.sh` does.
"""

from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from gh_export.attachments import AttachmentDownloads
from gh_export.followed import followed_prs

SCRIPT = Path(__file__).resolve().parent / "export-github-item.py"
spec = importlib.util.spec_from_file_location("export_github_item", SCRIPT)
assert spec is not None and spec.loader is not None
exporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exporter)

ME = {"login": "vzakharov"}
AT = "2026-12-29T10:00:00Z"


def item(number: int, body: str, is_pr: bool = True) -> dict[str, Any]:
    return {
        "number": number,
        "title": f"Item {number}",
        "state": "open",
        "html_url": f"https://github.com/owner/repo/pull/{number}",
        "user": ME,
        "created_at": AT,
        "updated_at": AT,
        "body": body,
        **({"pull_request": {}} if is_pr else {}),
    }


def comment(cid: int, body: str) -> dict[str, Any]:
    return {"id": cid, "user": ME, "created_at": AT, "body": body}


class FollowedPrs(unittest.TestCase):
    def test_the_line_is_read_wherever_it_stands(self) -> None:
        self.assertEqual(followed_prs("Follows up #12\r\n\r\n## Summary\n", 20), [12])
        self.assertEqual(followed_prs("## Summary\n\nFollows up #12, #13.\nFollows up #9", 20), [9, 12])

    def test_prose_a_later_number_and_no_body_name_nothing(self) -> None:
        for body in ("This follows up #12", "- Follows up #12", "Follows up #20", "Follows up #21", "", None):
            with self.subTest(body=body):
                self.assertEqual(followed_prs(body, 20), [])


class Export(unittest.TestCase):
    def setUp(self) -> None:
        self.items: dict[int, dict[str, Any]] = {}
        self.comments: dict[int, list[dict[str, Any]]] = {}
        self.records: list[tuple[str, int]] = []
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        for name, stand_in in (
            ("api_get", self.get),
            ("api_paginated", self.pages),
            ("fetch_thread_resolution", lambda repo, number, token: {}),
            ("download_attachments", lambda urls, out, token: AttachmentDownloads({}, {})),
            ("previous_export", self.previous),
        ):
            patch = mock.patch.object(exporter, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)

    def get(self, path: str, token: str) -> dict[str, Any]:
        kind, number = path.split("/")[-2:]
        return self.items[int(number)] if kind == "issues" else {"number": int(number)}

    def pages(self, path: str, token: str) -> list[dict[str, Any]]:
        kind, number, what = path.split("/")[-3:]
        return self.comments.get(int(number), []) if (kind, what) == ("issues", "comments") else []

    def previous(self, md_path: Path, pr: dict[str, Any], repo: str, token: str) -> None:
        self.records.append((md_path.as_posix(), pr["number"]))

    def verdict(self, number: int) -> str:
        text = Path(f"docs/pr/{number}/pr.md").read_text()
        return text[text.index("## Awaiting an answer") :].split("\n---\n")[0]

    def test_the_followed_prs_posts_count_and_link_into_its_export(self) -> None:
        self.items = {20: item(20, "Follows up #12"), 12: item(12, "The original.")}
        self.comments = {20: [comment(1, "rename Y")], 12: [comment(2, "not convinced")]}
        exported = exporter.export(20, "owner/repo", "token", False)
        self.assertEqual([one.number for one in exported], [20, 12])
        verdict = self.verdict(20)
        self.assertIn("## Awaiting an answer: 2", verdict)
        self.assertIn("- **C01** @vzakharov (human)", verdict)
        self.assertRegex(verdict, r'- \*\*#12\*\* \*\*C01\*\* .*"not convinced" → \[↓\]\(\.\./12/pr\.md#c01\)')
        self.assertIn("## Awaiting an answer: 1", self.verdict(12))
        # Both exports are committed on the follow-up's branch.
        self.assertEqual(sorted(self.records), [("docs/pr/12/pr.md", 20), ("docs/pr/20/pr.md", 20)])

    def test_a_chain_is_walked_to_its_end(self) -> None:
        self.items = {30: item(30, "Follows up #20"), 20: item(20, "Follows up #12"), 12: item(12, "")}
        self.comments = {12: [comment(2, "still not convinced")]}
        exporter.export(30, "owner/repo", "token", False)
        self.assertIn("(../12/pr.md#c01)", self.verdict(30))
        self.assertIn("## Awaiting an answer: 1", self.verdict(30))
        self.assertEqual({head for _, head in self.records}, {30})

    def test_a_named_issue_is_not_exported(self) -> None:
        self.items = {20: item(20, "Follows up #12"), 12: item(12, "An issue.", is_pr=False)}
        self.assertEqual(len(exporter.export(20, "owner/repo", "token", False)), 1)
        self.assertFalse(Path("docs/issue").exists())


if __name__ == "__main__":
    unittest.main()

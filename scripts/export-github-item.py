#!/usr/bin/env python3
"""Export a GitHub issue or pull request to Markdown plus downloaded attachments.

Usage:
  python3 scripts/export-github-item.py <number|issue-url|pr-url> \
      [--repo OWNER/REPO] [--include-resolved]

Issues land in docs/issue/<n>/issue.md, pull requests in docs/pr/<n>/pr.md; both
put downloaded attachments under <out-dir>/attachments/. A bare number works for
either — the type comes from the API, not from the argument. A PR export also
carries its review threads: review bodies, inline comments grouped into reply
chains, the lines each chain hangs off, and whether the reviewer resolved it.

Threads the reviewer resolved are left out by default, with a count line in the
review section marking how many; `--include-resolved` keeps them.

Conversation comments and review threads are always indexed — one row each,
carrying who posted last, when, and the thread's resolved state — so a consumer
reads the index and follows a link to the body rather than the whole document.
A PR export opens, right under its header, on `## Awaiting an answer`: `/handle`
Step 2's tail and novelty tests already run, so the work is the first thing read.
The novelty test reads the export the branch last committed, so run it from the
repository root. A review too large to read in one context opens that section on
a warning, measured against the context budget's warning line
(`$MUTHUR_CONTEXT_BUDGET_WARN`, or the hook's default).

A PR whose body says `Follows up #<n>` works a review left on a merged PR, so
that PR is exported beside it and its unanswered posts count in the same
section (`scripts/gh_export/followed.py`).

Exit status is non-zero when any attachment fails to download; the Markdown is
still written, with the failed attachments still linked remotely.

Auth: uses $GH_TOKEN (or $GITHUB_TOKEN) if set, otherwise falls back to
`gh auth token`. A token is required to download GitHub's private user-image
attachment URLs (private-user-images.githubusercontent.com), which auth-gate
even when the issue itself is public.

The pieces live in `scripts/gh_export/`; running this file as
`python3 scripts/export-github-item.py` puts `scripts/` on `sys.path[0]`, so
both `gh_export` and `lib` resolve as PEP 420 namespace packages from any
working directory — no `__init__.py`, no `sys.path` manipulation.

Stdlib only — no third-party deps, here or under `gh_export/`. Python 3.9+.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any, NamedTuple

from gh_export.api import (
    GraphqlError,
    api_get,
    api_paginated,
    fetch_thread_resolution,
)
from gh_export.attachments import (
    AttachmentDownloads,
    collect_attachment_urls,
    download_attachments,
    rewrite_attachment_refs,
)
from gh_export.cli import context_warn_line, parse_args
from gh_export.authorship import split_agent_footer
from gh_export.awaiting import ExportSize, awaiting_rows, awaiting_section, followed_rows
from gh_export.followed import followed_prs
from gh_export.index import indexed_section
from gh_export.markdown import comments_parts, header_section
from gh_export.previous import previous_export
from gh_export.reviews import review_parts
from gh_export.timeline import timeline_section
from lib.github import (
    AllRoutesFailed,
    die,
    format_route_statuses_and_bodies,
    gh_token,
)

DOCS_ISSUE_ROOT = Path("docs") / "issue"
DOCS_PR_ROOT = Path("docs") / "pr"


def _clear_sibling_bodies(out_dir: Path) -> None:
    """Bodies render inline, so a sibling file holding them is stale."""
    shutil.rmtree(out_dir / "threads", ignore_errors=True)
    comments = out_dir / "comments.md"
    if comments.exists():
        comments.unlink()


class Exported(NamedTuple):
    number: int
    md_path: Path
    size: ExportSize
    # The posts awaiting an answer on this item alone.
    awaiting: list[str]
    downloads: AttachmentDownloads


def export(
    number: int,
    repo: str,
    token: str,
    include_resolved: bool,
    followed_by: dict[str, Any] | None = None,
) -> list[Exported]:
    """Write the item's export, and that of every PR it follows up; its own
    comes first. For an item another PR's body names, `followed_by` is the PR the
    walk started from, on whose branch every export is committed; such an item is
    left out when it is an issue."""
    base = f"repos/{repo}/issues/{number}"

    pr: dict[str, Any] | None = None
    reviews: list[dict[str, Any]] = []
    review_comments: list[dict[str, Any]] = []
    resolved_by_comment_id: dict[int, bool] = {}
    try:
        # The issues endpoint serves PRs too, and is the only one carrying the
        # conversation comments and timeline.
        item = api_get(base, token)
        is_pr = item.get("pull_request") is not None
        if followed_by and not is_pr:
            return []
        comments = api_paginated(f"{base}/comments", token)
        timeline = api_paginated(f"{base}/timeline", token)

        if is_pr:
            pr_base = f"repos/{repo}/pulls/{number}"
            pr = api_get(pr_base, token)
            reviews = api_paginated(f"{pr_base}/reviews", token)
            review_comments = api_paginated(f"{pr_base}/comments", token)
            resolved_by_comment_id = fetch_thread_resolution(repo, number, token)
    except AllRoutesFailed as exc:
        die(
            f"GitHub API request for #{number} failed on every route:\n"
            f"{format_route_statuses_and_bodies(exc.failures)}"
        )
    except GraphqlError as exc:
        die(f"GitHub GraphQL query for #{number}'s review threads failed: {exc}")

    out_dir = (DOCS_PR_ROOT if is_pr else DOCS_ISSUE_ROOT) / str(number)
    attachments_dir = out_dir / "attachments"
    md_path = out_dir / ("pr.md" if is_pr else "issue.md")

    body_by_agent, body_md = split_agent_footer(item.get("body") or "")
    body_md = body_md or "_No description._"
    prose = [
        body_md,
        *(c.get("body") or "" for c in comments),
        *(r.get("body") or "" for r in reviews),
        *(rc.get("body") or "" for rc in review_comments),
    ]
    downloads = download_attachments(
        collect_attachment_urls("\n\n".join(prose)), attachments_dir, token
    )
    url_to_relative = downloads.url_to_relative

    body_md = rewrite_attachment_refs(body_md, url_to_relative)
    noun = "this pull request" if is_pr else "this issue"

    comments_heading, comment_items = comments_parts(comments, url_to_relative)
    review_prelude, thread_items = review_parts(
        reviews,
        review_comments,
        url_to_relative,
        resolved_by_comment_id,
        include_resolved,
    )

    # An empty section is left out rather than joined as "" — an empty element
    # would leave a stray blank line in every export that lacks it.
    parts: list[str] = [header_section(item, pr, body_by_agent)]
    parts.extend(
        [
            "## Body",
            "",
            body_md,
            "",
            "---",
            "",
        ]
    )
    if comment_items:
        parts.extend([comments_heading, indexed_section(comment_items)])
    if review_prelude:
        parts.append(review_prelude)
    if thread_items:
        parts.append(indexed_section(thread_items))
    parts.append(timeline_section(timeline, noun))

    size = ExportSize.of("\n".join(parts))
    awaiting: list[str] = []
    followed: dict[int, Exported] = {}
    # Rendered last and placed under the header: the verdict measures the export
    # around it, and takes in those of the PRs this one follows up.
    if pr:
        walk_start = followed_by or pr
        for earlier in followed_prs(item.get("body"), number):
            for one in export(earlier, repo, token, include_resolved, walk_start):
                followed[one.number] = one
        try:
            previous = previous_export(md_path, walk_start, repo, token)
        except AllRoutesFailed as exc:
            die(
                f"Reading #{number}'s last committed export failed on every route:\n"
                f"{format_route_statuses_and_bodies(exc.failures)}"
            )
        awaiting = awaiting_rows(
            comments, reviews, review_comments, resolved_by_comment_id, include_resolved, previous
        )
        rows, around = list(awaiting), size
        for one in followed.values():
            rows += followed_rows(one.number, one.awaiting)
            around += one.size
        parts.insert(1, awaiting_section(rows, previous, around, context_warn_line()))

    out_dir.mkdir(parents=True, exist_ok=True)
    _clear_sibling_bodies(out_dir)
    md_path.write_text("\n".join(parts), encoding="utf-8")
    return [Exported(number, md_path, size, awaiting, downloads), *followed.values()]


def main() -> None:
    number, repo, include_resolved = parse_args(sys.argv)
    failed: list[str] = []
    for one in export(number, repo, gh_token(), include_resolved):
        print(f"Wrote {one.md_path}")
        downloaded, failures = one.downloads.url_to_relative, one.downloads.failures
        total = len(downloaded) + len(failures)
        if total:
            print(
                f"Downloaded {len(downloaded)}/{total} attachment(s) "
                f"under {one.md_path.parent / 'attachments'}"
            )
        for url, reason in failures.items():
            print(f"Failed to download {url}: {reason}", file=sys.stderr)
        if failures:
            failed.append(
                f"{len(failures)} of {total} attachment(s) failed; "
                f"{one.md_path} still links to them remotely."
            )
    if failed:
        # The prose is worth having without its images, so the export stays
        # written and the exit code carries the failure — the Markdown still
        # points at whatever did not download.
        die("\n".join(failed))


if __name__ == "__main__":
    main()

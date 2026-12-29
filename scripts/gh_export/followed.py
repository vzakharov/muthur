"""The merged PRs a PR follows up.

A review left on a PR that has merged is worked on a branch of its own
(`.claude/skills/handle/after-merge.md`), and the replies go where the comments
are, on the merged PR. A reviewer who disagrees answers there too, so whatever
asks what still awaits an answer on the follow-up asks it of the PR it follows
up as well. The follow-up's body names that PR, on a line of its own that
`.claude/skills/pr/SKILL.md` Step 4 writes.
"""

from __future__ import annotations

import re

_LINE = re.compile(r"^Follows up #(\d+)\b", re.MULTILINE)


def followed_prs(body: str | None, number: int) -> list[int]:
    """The numbers PR `number`'s body names. A PR follows up only ones older
    than itself, which is also what ends a walk along a chain of them. What a
    line names may be an issue, so the caller checks that it is a PR."""
    named = {int(match) for match in _LINE.findall(body or "")}
    return sorted(n for n in named if n < number)

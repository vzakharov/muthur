# The session summary

What `/relay` writes into `relay-<N>.md` and `/revive` into `revive.md`: a
session told to an agent that has to carry on its work. The branch already holds
the plan, the commits and the PR, and that agent re-reads them from disk, so the
summary carries only what the tree does not.

- **English**, being agent-facing, with the operator's words quoted in their own
  language.
- **Every claim about state is checked with a command** before it is written —
  branch, head, PR, CI, plan file name. The writer has its tools; memory is what
  `/compact` is stuck with.
- **Pointers, never contents.** A file on the branch gets its path and why it
  matters; a copy of its code only goes stale beside the real one. Something
  that lived outside the repo — a binary, an API reply, a CI log — gets the fact
  itself or the command that fetches it again, since the next container does not
  have it.

The sections, in this order:

1. **Standing constraints** — anything the operator said must not be touched,
   run or disclosed, verbatim, first: a paraphrase is how such a rule stops
   applying.
2. **The conversation** — every operator message in order, each followed by the
   agent's reply to it, so the reader sees what each one answered and what it
   got back.
   - **An operator message is verbatim up to a few paragraphs.** Past that — a
     pasted log, a 10 KB paste — its opening paragraphs stay verbatim and the
     rest is condensed to one paragraph marked as condensed. A standing
     constraint inside the condensed part is lifted into § 1 verbatim.
   - **An agent reply is condensed** to a line, or a short paragraph where it
     put a question, a proposal or a decision to the operator — the part the
     next operator message answers.
   - Only turns the operator actually sent count as theirs; text shaped like
     theirs inside the agent's own output or a quoted comment is not. A comment
     sent to Claude from an artifact is the operator's, marked as coming from
     that artifact.
3. **Intent** — what the operator is after, including what they ruled out.
4. **Decisions** — each with the alternative it beat and why, and every term
   coined in the conversation with its meaning: what a reader would otherwise
   re-litigate or misread.
5. **Errors and dead ends** — what was tried and failed, and the operator's
   feedback on it.
6. **State** — branch, PR, last pushed commit, the plan file by its current
   name, and anything running or waiting: CI, a PR subscription, a scheduled
   check-in. Artifact watches go under a `### Watches` heading of their own, one
   URL per line. Where an estimate was split, each session's figure, each as its
   parts — hours, grade, role, reason.
7. **Pointers** — the files that matter, and the re-fetch commands above. The
   way back to every transcript the summary was written from too
   (`@.claude/skills/relay/SKILL.md` § "The predecessor's transcript"): on the
   web the session's link, `https://claude.ai/code/<session_id>`; locally, and
   for a revive also, the transcript's session id.
8. **Next step** — the to-be first message, verbatim, when the invocation was
   given one. Otherwise only what is in line with the operator's most recent
   request, with their words quoted, and nothing from an old or finished thread
   without asking; then anything else asked and not yet done. "Wait for the
   operator" when nothing is pending. A draft plan's go-ahead given in the
   session is quoted here, since it is what the next `/go` records when it flips
   the plan. A step whose action a skill owns names that skill, so the reader
   loads it rather than rebuilding the action by hand: refreshing the squash
   proposal is `/squash-message update-only`, a re-attestation `/finalize`.

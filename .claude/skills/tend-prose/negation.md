# Lens 4 — is it about a thing that isn't there?

`@.claude/skills/tend-prose/SKILL.md`'s negation lens. The removed-noun list it
reads is built in that skill's Step 1.

When a change removes something the prose described, the reflex is to **negate
the sentence in place** rather than delete it. The mention survives as its own
denial, and every later reader pays for a thing that is not there. Tells:

- **A subject from Step 1's removed-noun list.** The name survives only inside
  prose; grep says the tree no longer has it.
- **A negated predicate in clean present tense** — "X is not a Y", "nothing
  generates X", "X is not a segment". No change verb, which is exactly why lens
  2 waves it through. § "The sweep" is its search.

The test: **with the sentence gone, would its subject have crossed the reader's
mind at all?** If the sentence is the only reason they are thinking about the
thing, the sentence is what put the bear there — which is Dostoevsky's point in
_Winter Notes on Summer Impressions_: set yourself the task of not thinking
about a polar bear, and the cursed thing comes to mind every minute. Denying a
removed thing sets the reader that task.

**The discriminator — constraint or residue.** This is where the lens
over-deletes if you run it on the tells alone, because a codebase's prose is
properly full of negative rules. Apply the test and the two separate cleanly: a
constraint's subject is something the reader reaches for **anyway**, so it
crosses their mind with or without the sentence.

- _"Dev artifacts go under gitignored `tmp/`, not as new `.gitignore` entries."_
  — a **constraint**. The next editor reaches for a `.gitignore` line whether or
  not anything was ever removed. Keep it.
- _"Copy is not a segment — every string sits in the module that renders it."_ —
  **residue**, if the copy catalogue was just deleted. Nobody reading the
  current tree would propose a catalogue; the sentence exists to answer the
  draft that had one. Cut it.

Same grammar, opposite verdicts: residue guards against something a previous
draft did, which no longer threatens anyone.

**A change whose point is removing something is where bears breed, and whoever
has the removed thing in mind — its author, or a reviewer reading the `-` lines
— cannot tell whether a fresh reader would think of it.** On such a change,
judge each candidate against the resulting file with the diff closed, and read
every line touching the removed behaviour's situation, not only the negator
hits: once a skip for branches that hold all the work is gone, "it runs after
every turn, a branch that holds all the work included" denies the skip without a
negator. A call still close after that goes to the operator, who reads the
result rather than the history.

## Fixes

- **Delete.** A sentence whose whole content is that something is absent has
  nothing to restate positively, so this lens cuts where the others rewrite.
- **Keep the fact, drop the denial** where the mention carries a live fact
  alongside it. Rephrase as what _is_ there: "The mark is not generated —
  `public/aeapp-mark.svg` is committed" → "**One committed
  `public/aeapp-mark.svg` serves every consumer**", the page, the favicon and
  the Open Graph card alike.
- **Keep** a negative sentence that passes the constraint-vs-residue
  discriminator. A rule against a temptation the reader has anyway is a
  constraint, and cutting it is the false positive this lens must not produce.

## The sweep

Step 3's order runs this lens before the lens that manufactures bears:
durability's own fix turns "the emoji is no longer parsed" into "nothing parses
the emoji". So once every fix is applied, grep the **resulting** text of each
prose line in scope — every added line, plus whatever this lens read outside the
diff:

```bash
git diff -U0 <range-start> -- <files> | grep '^+' \
  | grep -niE "\b(not|no|nothing|none|neither|nor|never|nobody|without|cannot)\b|n't\b"
```

`<range-start>` against the working tree, so the uncommitted fixes are what gets
read. Only comments and Markdown prose count: a flag (`--no-sandbox`), a string
literal or a code span is code, and code is never a bear.

**The grep proposes; the discriminator decides.** Most negative sentences in a
codebase are constraints, so every hit goes through the constraint-vs-residue
test above, and only residue is fixed, by § "Fixes". A `no longer` hit is a
durability miss: rephrase it there, then put the rephrasing through the same
test.

The sweep belongs to lens 4 and runs wherever it does. It also runs after a
`durability` single-lens pass, over the lines that pass rewrote.

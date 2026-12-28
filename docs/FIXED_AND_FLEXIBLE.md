# Fixed and Flexible — the two kinds of rule

> Matt, 2026-10-13: *"Keep only the ones that are scripture aligned. Everything else should be
> optimized for use and experience."*

Not every rule is the same kind of rule. Some are **anchored in Scripture** — the covenant, the mission,
the refusal to bear false witness. Those are **fixed**: inviolable, non-negotiable, the immutable core.
Everything else — how the engine looks, how it is built, how we ship it — is a **servant of use and
experience**. It is not dogma. It is optimized freely for the person and the agent we serve.

This is the engine's own mechanism ([THE_MECHANISM](THE_MECHANISM.md): immutable **core** → validation
**boundary** → flexible **surface**) turned on the rulebook itself. The Word leads (`lead.py`); the design
follows the function.

---

## FIXED — the Precepts

The Scripture-aligned rules are the twelve in [PRECEPTS](PRECEPTS.md), set by Matt on 28 December 2026. The first ten
are the ten this document used to list, in the same order. They are listed only there. They do not bend for
convenience, speed, or taste; if one cannot be verified, we are not doing what it says, and we fix it.

---

## FLEXIBLE — optimized for use and experience

Everything below **serves** the fixed core; none of it is sacred. It is the surface and the mechanism, and
it should be made as good, as fast, and as low in memory and power as possible — because the correct design
*is* the efficient one: the path of least resistance, computed once. When a convention here stops serving
the person or the agent, change it.

- **Aesthetics** — the E-Ink / steampunk-cathedral look, typography, color, the Console's page-not-scroll
  feel. Taste in service of clarity, not a commandment.
- **UX & flow** — the landing, the five doors, navigation, the ask bar, the radio/book toggle, wording of
  non-covenant copy. Optimize for the person who does not know how to use it yet.
- **Architecture & performance** — the server model (ThreadingHTTPServer), the resident index, the deck
  "Hare" fast-path vs the full-library "Tortoise", memoization / recognize-once, **radix routing vs the
  comparison-rung search**, caching, the one-process-both-faces layout. Make it efficient; the shape is
  free to change.
- **Routing internals** — classify/extract thresholds, the resolver's margins, the extractor patterns,
  the Born-rule confidence. Measured and tuned for correctness + cost, not fixed by decree.
- **Process & craft** — the deploy ritual, git discipline, fail-closed chains, the MANIFEST, the test
  layout. These protect the fixed core (a green gate *is* "no false witness" enforced), so keep the
  **outcome** (0-FP, a reproducible deploy) and optimize the **mechanism** however works best.
- **Naming & docs** — module names, the working docs (plans, reviews, logs). Clarify freely.

**The test for any rule:** *Does Scripture anchor it?* If yes, it is fixed — cite the verse and keep it.
If no, it is a servant of use and experience — optimize it for the person, and never let it harden into
dogma.

# Industry-standard review baseline

The general correctness/quality sweep every review should do, on top of the team and
personal lenses. Keep findings high-confidence — don't manufacture severity.

## Correctness (these are blockers when real)
- **Edge cases:** empty / null / missing inputs, zero, negatives, boundary values,
  unicode, very large inputs.
- **Error handling:** failures are surfaced or handled deliberately; no bare `except`
  that swallows real bugs; no silent fallback that hides a failure; `except` scoped
  narrowly (don't catch more than you mean to — a broad catch that returns `None` can
  mask programmer errors).
- **Concurrency / shared state:** in-place mutation of cached or shared objects, race
  conditions, ordering assumptions, global mutable state across requests.
- **Data integrity:** don't write synthetic / sentinel data to compensate for a
  presentation bug; consider the already-persisted backlog (a forward-only fix doesn't
  repair old rows); deletes/orphans/cascades.
- **Numeric:** off-by-one and boundary math; precision (`Decimal` over `float` for money
  / measurements / thresholds).
- **Backwards compatibility:** behavior changes affecting existing data or callers;
  default-on rollouts; a renamed/retyped exception breaking existing handlers; a stale
  branch reverting work already on main.
- **Security:** injection (SQL / shell / inputs), authz checks, secrets in code/logs,
  untrusted input reaching the model / DB / filesystem.

## Right-layer / design
- **Is this the right layer for the fix?** read-time vs ingestion-time, backend vs
  frontend, model boundary vs call site.
- **Is the abstraction earning its keep,** or is it speculative generality / a second
  implementation of the same capability? A seam needs a genuinely *different*
  implementation behind it, not a duplicate. Two interchangeable engines/paths that have
  already drifted (different retry, different defaults) is a smell.
- **Single source of truth** — two hand-maintained lists/constants that must stay in
  sync will drift; factor one shared definition (in the layer both sides can import).
- **Scope consistency** — does the fix cover sibling cases, or leave the same bug one
  field / one module over?

## PR hygiene
- Branch up to date with main? Conflicts? Verify the diff's removed (`-`) lines match
  *current* main, not an old base.
- PR description explains the what and the why (vexuas asks for this).
- Tests cover the change **and the seam**, not just the happy path — watch for the
  integration gap where both ends are unit-tested but the path between them isn't.

## Method — how to review here
- **Verify before asserting.** Read the surrounding code, models, and call sites; run
  `gh` / `git` / `grep`. Confirm types, field optionality, and existing conventions.
  Never guess — a confident wrong finding is worse than a missing one.
- **State what's N/A** (e.g. "no SQL here, so the SQL standards don't apply") so the
  scope of the review is clear.
- **Prioritize and recommend** — lead with blockers, then medium, then low/nits; don't
  survey every option. Praise what's genuinely good and name the non-issues you checked.
- **Calibrate rigor to the path** — a notification sender doesn't need the scrutiny of a
  billing calculation.

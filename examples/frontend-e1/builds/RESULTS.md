# E1: paired dashboard result

Open either arm's index.html directly in a browser. Both builds use the same
synthetic brief and baseline full-stack guidance. Two separate native Codex
sessions used gpt-6.2-sol at medium reasoning. The treatment session additionally
read the exact instruction-only Rune-derived skill installed and verified in a
disposable AEK project. It produced its own DESIGN.md. No Rune runtime or paid
extension was used. The activation manifest remains opt-in.

The comparison was baseline-first rather than randomized, with no enforced
hard token cap. The rubric review was not blind. This is one pair, not evidence
of general performance or a reason to enable the skill by default.

## Browser and regression results

Chromium 159, 320 and 1440 CSS px: each arm passed all 12 recorded assertions
at both widths, including default data/detail, combined search/filter, selected
detail, no matches, recovery/reset, loading and empty fixtures, Retry from the
error fixture, and no page overflow. Both had zero captured JavaScript errors and
external HTTP requests. Keyboard coverage was reaching a filter and activating
the selected row; it was not a complete keyboard or screen-reader audit. Retry
waited for the restored row in both arms so asynchronous hash navigation was
not misreported as a failure. The independent AEK regression run passed 56
tests covering skills, installation and workflows. Ruff also passed.

## Visual review

- Grouping: A and B tie at desktop; both put filters above the queue and
  active evidence beside it. B's stacked mobile rows separate the full check
  name from owner and status. A's narrow table breaks the owner header and
  wraps the long check into many lines.
- Hierarchy: B's serif heading and evidence accent provide a more distinct
  visual direction. A's four independent overview cards are familiar and easy
  to scan. Both make the current row and evidence clear.
- Density: A is compact and appropriate for a wide operations view; B uses
  more vertical space on mobile in exchange for fewer awkward text breaks.
  Both place the details below the mobile list, which creates a long scroll.
- Consistency: both are usable; B has an explicit color, typography,
  component-state and responsive contract in DESIGN.md. That documentation,
  rather than a universal visual win, is the most transferable outcome.

Recommendation: keep the skill optional. Choose B's mobile row structure for
a next iteration and preserve the useful at-a-glance scan of A. Do not start
the backend milestone until the owner has reviewed the pair.

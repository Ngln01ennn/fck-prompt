---
name: fix
description: Fix a bug by isolating the root cause, writing a failing regression test, applying the minimal patch, and proving the suite is green. Use when the user types $fix or describes something broken, crashing, failing or wrong.
---

# $fix: root cause, regression test, minimal patch

## Steps
1. **Reproduce.** Find or write the smallest command, test or input that shows the bug. If you cannot reproduce it, say what you tried and what evidence is missing before changing code.
2. **Isolate the root cause.** Trace from the symptom to the first line where state goes wrong. Name that line and explain the cause in one or two sentences. Fix causes, not symptoms.
3. **Write the regression test first.** It must fail for the reason you identified. Run it and keep the failing output.
4. **Patch minimally.** Change only what the root cause requires. Keep public behaviour that is not part of the bug.
5. **Prove it.** The regression test passes, the full suite passes, and any related build or type check is clean.

## Report
- Root cause: `file:line` and the one-sentence explanation.
- Regression test name, red before and green after.
- The full-suite result.

## Do not
- Wrap the failure in try/except or a broad null check just to silence it.
- Bundle unrelated cleanups into the fix.

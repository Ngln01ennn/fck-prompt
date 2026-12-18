---
name: ship
description: Ship a feature end to end from a one-line request. Use when the user types $ship or asks to build, add, implement or wire up something; inspect the repo, make a tight plan, write the code and tests, and verify the diff.
---

# $ship: feature in, verified diff out

The user gave you one line on purpose. Do not ask them to expand it; read the repo instead.

## Steps
1. **Inspect.** Read `AGENTS.md` if present, the entry points, and the two or three files closest to the request. Find how similar features are already built and copy that shape.
2. **Plan in five lines or fewer.** Files to change, new files, the test you will add, and the command that proves it works. Print the plan, then continue without waiting.
3. **Implement.** Smallest change that fully delivers the feature. Follow existing naming, error handling and style. No new dependencies unless the request needs one; say why if you add it.
4. **Test.** Add or extend a test that fails without the feature. Run the project's test command and any build or type check.
5. **Verify the diff.** Re-read your own diff: remove debug output, dead code and unrelated formatting changes.

## Report
- What changed, as a short list of files with one line each.
- The exact commands you ran and their results.
- Anything you deliberately left out of scope.

## Do not
- Refactor code the feature does not touch.
- Claim it works without having run the check.

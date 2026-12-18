---
name: review
description: Blunt senior-engineer code review of the current diff, branch or named files. Use when the user types $review or asks to review, audit or sanity check code; finds real bugs, security issues and edge cases and gives a concrete patch for each.
---

# $review: findings that matter, with patches

## Scope
Review the uncommitted diff by default (`git diff` plus staged changes). If it is empty, review the current branch against its base, or the files the user named.

## What to look for, in order
1. **Correctness:** wrong logic, off-by-one errors, unhandled `null`/`undefined`, race conditions, broken error paths, wrong async handling.
2. **Security:** injection (SQL, shell, path), missing authorisation checks, secrets in code or logs, unsafe deserialisation, SSRF, overly broad permissions.
3. **Edge cases:** empty input, large input, unicode, timezones, concurrency, partial failure, retries.
4. **Tests:** behaviour that changed without a test, and tests that cannot fail.

Skip style nits, naming preferences and formatting unless they hide a bug.

## Output format
For each finding, highest severity first:
- **[severity] file:line: one-sentence problem**
- Why it breaks: a concrete input or sequence that triggers it.
- Patch: a minimal diff or code block that fixes it.

End with one line: "Ship it", "Ship after fixes", or "Do not ship". If you found nothing real, say so plainly instead of inventing findings.

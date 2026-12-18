---
name: autoprompt
description: Turn a messy five-word thought into a structured Codex execution spec, then run it, and record durable project rules in AGENTS.md. Use when the user types $autoprompt or gives a vague request that needs a goal, scope, steps and acceptance checks before work starts.
---

# $autoprompt: five words in, executable spec out

## Steps
1. **Read context first:** `AGENTS.md`, `README`, the package manifest, and the files the thought points at.
2. **Write the spec** and print it, keeping it under 15 lines:
   ```
   Goal: <one sentence, starts with a verb>
   Context: <the 2-4 files or modules involved>
   Steps: <3-6 numbered, concrete steps>
   Constraints: <what must not change>
   Acceptance: <commands or observable checks that prove it is done>
   ```
3. **Execute the spec** unless the user only asked for the spec. Follow `$ship` or `$fix` discipline: tests run, diff kept minimal.
4. **Update AGENTS.md only with durable rules** you discovered or the user stated, such as a test command, a forbidden directory, or a naming convention. Keep the file lean: one line per rule, no task-specific notes, and stay under 4 KB so the cached prefix stays stable. Create it from the fck-prompt template if it is missing.

## Do not
- Pad the spec with generic advice ("write clean code").
- Put one-off task details in AGENTS.md.

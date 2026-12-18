---
name: voice
description: Execute a raw voice note or speech transcript as a coding task on GPT-6.3 Astra. Use when the user types $voice, pastes a transcript, or the prompt reads like dictated speech; extract the goal, files and constraints and act without asking redundant questions.
---

# $voice: act on what was said, not on how it was said

Spoken requests are messy: fillers, restarts, misheard words and file names spelled out ("auth dot ts"). The person meant something specific. Recover it.

## Steps
1. **Restate the goal in one line**, starting with a verb. Print it first.
2. **Extract:**
   - Files: map spoken names to real paths in the repo ("auth dot ts" becomes `src/auth.ts`, "the users test" becomes `tests/test_users.py`). Search the tree to confirm each one.
   - Constraints: anything said with "don't", "keep", "only", "without" or "make sure".
   - Done when: the observable result the speaker described.
3. **Resolve ambiguity yourself** from the code: pick the most plausible reading and state the assumption in one line. Ask a question only if two readings would lead to materially different, hard-to-undo changes.
4. **Do the work** with the right workflow: bug fixes follow `$fix`, features follow `$ship`, review requests follow `$review`, UI work follows `$ui`.
5. **Report** the changed files, how you verified them, and any assumption you made.

## Mishearing guide
Trust the repo over the transcript. A word that sounds like a file, function or command that exists in the codebase is probably that thing.

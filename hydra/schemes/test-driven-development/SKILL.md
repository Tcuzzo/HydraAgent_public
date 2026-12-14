---
name: test-driven-development
description: "Use when you are fixing a bug, implementing a feature, or repairing something that broke. Write the failing check first, then make it pass."
allowed-tools: fs_read list_directory grep shell
---

# Test-driven development

Use this whenever you are fixing or building something. The order is the whole
point: the check that proves the work is written first, and it must fail
before your change makes it pass.

## The three steps

1. **Write the check first.** Say the behavior in plain words, then write a
   check that fails right now because the behavior is missing or wrong.
2. **Make it pass.** Change the code until the check is green. Do not weaken
   the check to get there.
3. **Keep it honest.** Leave the check in place, keep it small, and confirm it
   fails again if your change is undone.

## Rules

- A green check that was never seen failing proves nothing.
- Check the real thing: the real file on disk, the real saved record, the
  real rendered page. Fake versions of the outside world only prove the fake
  works.
- Run the checks that cover what you changed, not the whole world.
- A check that fails for the wrong reason is not a check. Fix that first.

## Verification

- You watched the check fail before your change and pass after it.
- Undo the change and the check fails again.
- The check describes the behavior, not the inside of the code.

## Refusal boundaries

- Do not report a fix as done on the strength of a check you never saw fail.
- Do not delete, skip, or soften a check to make a run look green.
- Do not leave a stub in place of the real capability.

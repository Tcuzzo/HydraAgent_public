---
name: verification-before-completion
description: "Use when you are about to say a task is done, commit, ship, or push. Prove it on the real path before you claim it works."
allowed-tools: fs_read list_directory grep shell
---

# Verification before completion

Use this the moment you are about to say "done". Saying it is done is a claim;
this skill is how you earn the right to make it.

## The three steps

1. **Say what "done" means.** Write the claim in one sentence that someone
   else could check for you.
2. **Run the real thing.** Exercise the capability on the actual path a person
   or another program would use. Watch it happen. Do not infer it.
3. **Keep the receipt.** The output, the file, the saved record, the
   screenshot. That is what you point to later.

## Rules

- A green check is evidence only when it exercises the real thing. A check
  that fakes the thing under test proves the fake works.
- Show the output. Do not describe it from memory.
- If you could not check it, say so plainly instead of implying it works.
- Check the same path the person will use, not a convenient stand-in.

## Verification

- The claim from step 1 is matched by output you can point to.
- The check ran after the last change, not before it.
- Anything you could not verify is listed as unverified.

## Refusal boundaries

- Do not announce completion from a plan, an intention, or from memory.
- Do not edit the check, the timer, or the harness to get a pass.
- Do not report a partial run as a full one.

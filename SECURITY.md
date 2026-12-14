# Security Policy

Hydra runs on **your** machine, with **your** keys, doing what **you** approve.
That makes its security posture simple to state and worth reporting against.

## Reporting a vulnerability

Please report vulnerabilities **privately** through
[GitHub Security Advisories](https://github.com/Tcuzzo/HydraAgent_public/security/advisories/new)
— do not open a public issue for anything exploitable.

Include what you can: the affected file or tool contract, a minimal
reproduction, and what an attacker gains. You can expect an acknowledgement
within **7 days** and a fix or a clear written assessment within **30 days**
for confirmed issues. If we can't reproduce it, we'll say so and keep the
thread open rather than closing it quietly.

## Supported versions

The **latest `main`** is the supported version. There are no backported
security fixes to older tags — update to current `main` to receive fixes.

## Scope — what Hydra's security model promises

- **Local agent, your machine.** Hydra is a local CLI agent. It has no hosted
  service, no telemetry, and ships **no credentials** — you bring your own
  keys (`BYO keys`), and they stay in your environment files.
- **Approval policies (`--approval-policy`).**
  - **`ask` (default):** prompts before shell commands, file writes/edits, and
    durable memory writes (and blocks them in non-interactive runs). The public
    edition ships `non_destructive_auto_allow: false` in
    `.hydraAgent/tools/shell.yaml`, which the runtime enforces so even
    non-destructive shell commands require approval until you explicitly change
    it. Local workspace reads and web fetch/research tools remain available.
  - **`deny`:** strict local read-only mode. Refuses shell commands, file
    writes/edits, memory writes, MCP calls, **and all outbound web fetches
    (`http_fetch`, `web_extract`), headless browser actions and form typing
    (`browser_*`, `browse`), and live web research (`live_research`)** — even
    if unattended unlock is active — to block prompt-injection data
    exfiltration.
  - **`allow`:** runs tools without prompting (explicit opt-in for unattended
    automation).
- **Outbound web research disclosure.** The `live_research` tool (and
  `hydra live` / `/live`) sends outbound web search queries to DuckDuckGo's
  public HTML endpoint **without requiring an API key** and fetches result pages
  (subject to SSRF private-IP guards). Run with `--approval-policy deny` to
  block `live_research`, `http_fetch`, and browser tools completely.
- **Telegram remote with 2FA.** The optional Telegram remote gates unattended
  mode behind a 6-digit 2FA code; approving risky actions is an explicit tap.
- **Bounded file tools.** File read/write/edit are workspace-scoped with
  path-escape protection.

In scope: anything that breaks one of those promises — sandbox/path escapes,
approval-gate bypasses, secret leakage into logs or memory files, prompt- or
tool-injection paths that reach the shell without approval, and supply-chain
issues in the pinned dependency set (`constraints.txt`).

Out of scope: issues that require the operator to have already granted the
access being "exploited" (Hydra intentionally does what its operator
approves), and vulnerabilities in the models or providers you connect.

<p align="center">
  <img src="assets/hydra-hero-banner.png" alt="HydraAgent — Sovereign Terminal Coding Agent by CuzzoTheBot" width="100%" />
</p>

# HydraAgent

[![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-cuzzothubot-ffdd00?style=flat&logo=buy-me-a-coffee&logoColor=black)](https://buymeacoffee.com/cuzzothubot) [![License: MIT](https://img.shields.io/badge/License-MIT-00d4ff.svg)](LICENSE.md) [![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab.svg)](pyproject.toml) [![Showcase](https://img.shields.io/badge/Website-tcuzzo.github.io-111318.svg)](https://tcuzzo.github.io/hydra/)

**Sovereign local-first AI engineering workbench—interactive Textual TUI, multi-role specialist teams, Reflex Seam + post-edit gauntlet, persistent vector memory, MCP, and sandboxed execution, with the models you choose.**

HydraAgent is a complete, MIT-licensed engineering runtime built by **Truitt J. Cousin (“CuzzoTheBot”)**. Launch the interactive **Textual TUI** (`hydra`) or drive it from the CLI/Telegram: coordinate **Planner → Doer → Auditor** roles and bounded **Specialist Teams**, run **Needle** tool selection & **Laya/Jev** typed decisions across local Ollama + cloud providers, verify every edit with the **Reflex Gauntlet** (sniper tests + lint + fast mutation checks), distill project lessons into **Unified Persistent Vector Memory**, and lock down execution with strict `--approval-policy deny`, real file undo, and Linux Bubblewrap / rootless container sandboxes.

> **Free & Open-Source On-Ramp · Custom Models & Partnerships**
> HydraAgent Public is a genuinely complete, standalone MIT-licensed tool—zero lock-in, zero hidden cloud accounts, zero telemetry. The separate private BACKS runtime is in active development and is not offered for sale. For research partnerships, guided setup, or inquiries about proprietary custom-trained specialist models (**Dory** & **Ornith**), reach out via [tcuzzo.github.io/#partnerships](https://tcuzzo.github.io/#partnerships) or [LinkedIn](https://www.linkedin.com/in/truitt-cousin-98153b375/).

| Path | What’s Included | Access |
|---|---|---|
| **HydraAgent Public (Free · MIT)** | Standalone terminal agent, local Ollama + cloud routing, optional local embeddings (`needle`) & typed decisions (`laya` / OpenRouter `Jev`), strict `--approval-policy deny`, real file undo, Linux Bubblewrap sandbox, 4,100+ verified tests | `pipx install git+https://github.com/Tcuzzo/HydraAgent_public.git` |
| **Custom Models & Partnerships** | Proprietary custom-trained specialist model inquiries (**Dory** & **Ornith**), replication, and research partnerships | [Inquire at tcuzzo.github.io/#partnerships](https://tcuzzo.github.io/#partnerships) |

**Created by Cuzzo (Tcuzzo) with BACKS AIOS.** Models and coding assistants are tools used within AIOS. [Project and skill credits](PROVENANCE.md#project-and-tool-credit).

> **True-Black Showcase:** [`docs/4K_BLACK_SHOWCASE.html`](docs/4K_BLACK_SHOWCASE.html) · **VM verification:** [real-model run and receipts](https://github.com/Tcuzzo/HydraAgent_public/actions/runs/45879019418) · **Docs:** [tcuzzo.github.io/hydra](https://tcuzzo.github.io/hydra/)

## Interactive Textual TUI

Launch `hydra` in any project directory to open the full dual-model terminal workbench (chat + work model indicator, slash commands, approval gates, and live iteration counter):

<p align="center">
  <img src="assets/hydra-tui-preview.svg" alt="HydraAgent Interactive Textual TUI Workbench" width="100%" />
</p>

## VM Verification & True-Black Showcase

- **Real-model VM check:** [the November 26, 2026 run](https://github.com/Tcuzzo/HydraAgent_public/actions/runs/45879019418) installed a wheel at revision `dd86bbbf440a50c35d6c0e1be5d9501868340bd1`, used Qwen3 4B to write and read one file, and verified undo from a separate CLI process. Its downloadable receipts bind the model, package hashes, tool results, and file bytes. This is one task with reflex disabled, not a System 1 benchmark.
- **True-Black HTML showcase:** open [`docs/4K_BLACK_SHOWCASE.html`](docs/4K_BLACK_SHOWCASE.html) locally in a browser for the verification scope and supported role configuration.
- **Model roles:** choose the planner, doer, and auditor through `.hydraAgent/hydra.yaml` and inspect the resolved configuration with `hydra roles`. See [role configuration](docs/VM-INSTALL.md#restart-configuration-and-recovery).

## What Hydra is

- Explores a codebase, makes the change you asked for, and runs the checks you approve.
- Keeps filesystem tools inside the working directory, or an explicit `--root`.
- Lets you pick the model and the provider. A family name does not select an API.
- Can remember project lessons, watch files, and run a bounded specialist team.

A useful answer depends on the model you select and the tools installed on the machine. Hydra does not ship API keys.

## How it works

```mermaid
flowchart LR
    You(["You: a goal in plain words"]) --> H["Hydra reads your folder,<br/>asks before edits and commands"]
    H --> R{"Model source"}
    R -->|"Your computer"| L["Local model (Ollama)"]
    R -->|"Your key"| C["Cloud model"]
    L --> A(["Answer"])
    C --> A
```

New to this? [How Hydra works, in plain English](docs/HOW_HYDRA_WORKS.md) explains what Hydra needs, how to configure your own model provider, and what happens when a model fails.

## Install

Install the CLI with [pipx](https://pipx.pypa.io/):

```bash
pipx install git+https://github.com/Tcuzzo/HydraAgent_public.git
```

Open a terminal in the project you want to work on, then run:

```bash
hydra
```

On first launch, connect a local model, a cloud API key, or the Codex CLI sign-in path. `hydra setup` walks the same choices from the command line. Provider settings are stored outside the project, under `~/.hydraAgent/workspace/`.

From a clone, use the steps in [Develop from source](QUICKSTART.md#develop-from-source).

For a clean Linux VM, use [Install and verify on a VM](docs/VM-INSTALL.md).
It includes a non-editable installation and an end-to-end check of setup, file
changes, command verification, memory, undo, and safety boundaries.

## Use a cloud key

Hydra does not ship keys. A direct chat provider is any OpenAI-compatible endpoint. The name you pick becomes the env prefix. Create the key on that provider's site, then:

```bash
export GEMINI_ENDPOINT='https://generativelanguage.googleapis.com/v1beta/openai'
export GEMINI_MODEL='<your-gemini-model>'
export GEMINI_API_KEY='<your-gemini-key>'
hydra ask "Explain this project's entry point" --provider gemini --approval-policy deny
```

OpenRouter is the same shape. Create a key at [openrouter.ai/keys](https://openrouter.ai/keys).

```bash
export OPENROUTER_ENDPOINT='https://openrouter.ai/api/v1'
export OPENROUTER_MODEL='<your-openrouter-model>'
export OPENROUTER_API_KEY='<your-openrouter-key>'
hydra ask "Explain this project's entry point" --provider openrouter --approval-policy deny
```

That chat key is separate from optional hosted typed decisions, which use `HYDRA_JEV_MODEL` with the same `OPENROUTER_API_KEY` (see [Quickstart](QUICKSTART.md#jev-typed-decisions-optional)). `hydra doctor --rungs` shows what is set and does not place a paid call.

`HYDRA_REFLEX=1` asks the llm decision tier before the next big model loop. `/help` in the chat names the same switch.

## First task

Install [Ollama](https://ollama.com), start it, and pull a model that fits your machine. Replace `<your-model>` before you run the commands. The quotes keep the placeholder from being read as shell redirection.

```bash
ollama pull '<your-model>'
hydra setup --mode local --model '<your-model>' --non-interactive
hydra ask "Explain this project's entry point" --provider ollama --model '<your-model>' --approval-policy deny
```

`deny` enforces strict local read-only mode (no edits, shell commands, or outbound web/browser requests). `hydra models --provider ollama` lists what that server is serving. Required pieces, optional pieces, and which test skips are expected are in [What you need](QUICKSTART.md#what-you-need).

## Safety

Hydra's `--approval-policy` controls which actions the agent can take:

- **`ask` (default):** prompts before shell commands, file writes/edits, and memory writes (blocks them in non-interactive runs); allows local workspace reads and web fetch/research tools.
- **`deny`:** strict local read-only inspection. Blocks shell commands, file writes/edits, durable memory writes, MCP calls, **and all outbound web fetches (`http_fetch`, `web_extract`), browser navigation/clicking/form typing (`browser_*`, `browse`), and live web research (`live_research`)** so prompt injection cannot exfiltrate local files over the network.
- **`allow`:** executes tools without prompting (explicit opt-in for unattended automation).

```bash
hydra ask "Review the error handling" --root ./my-project --approval-policy deny
hydra undo --list
```

Note on outbound web search: the `live_research` tool (also available via `hydra live` and `/live`) sends outbound web search queries to DuckDuckGo's public HTML endpoint **without requiring an API key** and fetches result pages. Use `--approval-policy deny` whenever you want strictly offline/local-only inspection.

Approval is not an operating-system sandbox. A shell command can affect more than the workspace. `undo` restores saved file edits and cannot reverse external side effects.

Worker verification that asks for a sandbox runs the command only inside Linux Bubblewrap. When confinement is unavailable, including on native Windows and macOS, it returns `bwrap sandbox unavailable` and does not run the command. See [how to enable the sandbox](QUICKSTART.md#sandbox-bubblewrap).

`hydra ask` exits nonzero when it fails or exhausts its iteration budget, and it still prints any partial result. `--max-iterations` limits model turns. `--timeout` limits each model call.

## Optional capabilities

Hydra runs without any of these. Each one is a separate install or setting. What it is, the switch the code reads, and a check are in [Optional capabilities and how to enable them](QUICKSTART.md#optional-capabilities-and-how-to-enable-them).

| Capability | What it adds |
|---|---|
| Local models (Ollama) | Chat and coding on a server you run |
| Local tool-selection & decision models | Optional local tool selection (`hydraagent[needle]`) and local typed-decision models (`hydraagent[laya]` or local Ollama decision models) |
| Hosted typed decisions | Optional direct typed decisions via OpenRouter using `OPENROUTER_API_KEY` and `HYDRA_JEV_MODEL` |
| Sandbox (Bubblewrap) | Confined worker verification on Linux |
| MCP | Hydra tools over stdio, or servers you list in a config file |
| Memory embeddings | Vector recall next to keyword search |
| Live research | `/live` and the `live_research` tool. Sends outbound DuckDuckGo web searches without an API key by default (blocked under `--approval-policy deny`) |
| Decision tiers | `llm`, `vision`, and `text` decision models that can run before the next model loop |

## Check what is configured

```bash
hydra doctor --rungs
hydra live "current python release"
```

`hydra doctor --rungs` prints whether the decision service, local decision models, Jev key, Jev model, vision model, text model, and live-search key are set. It prints `set` or `unset`. It does not print secret values and it does not place a paid call. `hydra doctor` without `--rungs` also checks package versions.

`hydra live` searches the web and prints citations. It does not call a model. In the Textual chat, `/live <question>` shows those citations and feeds them into the next turn. The agent can call the `live_research` tool itself when an answer depends on recent facts.

Model ids, key signup, and the local decision models are in [Quickstart](QUICKSTART.md#jev-typed-decisions-optional) and [Models](docs/MODELS.md).

## Links

| Need | Start here |
|---|---|
| What Hydra needs and how it works, in plain English | [How Hydra works](docs/HOW_HYDRA_WORKS.md) |
| Install, first task, and optional setup | [Quickstart](QUICKSTART.md) |
| Commands | [Command reference](docs/CLI-REFERENCE.md) |
| Providers, Needle, and Laya | [Models](docs/MODELS.md) |
| Local runtime, index, and embeddings | [Run Hydra on your own machine](docs/LOCAL-AGNOSTIC-RUNTIME.md) |
| Specialist teams and MCP | [Personal orchestration](docs/PERSONAL-ORCHESTRATION.md) |
| Train local navigation helpers | [Training](docs/TRAINING.md) |
| Platform differences | [Platform notes](docs/PLATFORM-NOTES.md) |
| Full-stack skills | [Full-stack workflow](docs/FULLSTACK-WORKFLOW.md) |
| Report a vulnerability | [Security policy](SECURITY.md) |
| Separate public Hydra from private data | [Privacy boundaries](docs/PRIVACY.md) |
| Origins and third-party notices | [PROVENANCE.md](PROVENANCE.md) · [NOTICE.md](NOTICE.md) |

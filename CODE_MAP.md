# CODE_MAP.md

Facts and locations only. One line per fact. Read this before walking the tree.

## Fingerprint

`git ls-files | sha256sum` → `c2a68ef7cc8495d6919037c4e8573eaf40abe20c7824d2217f0e619af9176d0f`

Refresh the map only when this differs from the live tree (files added, moved, or renamed).

## Entry points

- `python -m hydra` / `hydra` — CLI entry point; parser assembled in `hydra/__main__.py`.
- `bin/spawn-hydra` — single launch command for the interactive chat (`EliteTUI`).
- `gateways/tui/` — TUI surfaces; `gateways/tui/elite.py` and `gateways/tui/hydra_app.py` drive interactive chat.
- `gateways/telegram/` — Telegram operator gateway; `gateways/telegram/operator.py` is the operator command surface.
- `hydra/mcp_server.py` — stdio MCP server exposing scoped Hydra tools.

## Seams

| Path | Purpose |
|---|---|
| `hydra/policy.py` | Single risk authority (`TOOL_RISK`, `RISKY_TOOLS`, `MUTATING_TOOLS`, `OUTBOUND_WEB_TOOLS`) and `ApprovalPolicy` (`ask` / `deny` / `allow`). |
| `hydra/autonomy.py` | Command allowlist and tool-call classifier (`classify_tool_call`). |
| `hydra/cli/tool_binding.py` | Wraps every bound tool (filesystem, shell, web, browser, live research, memory, skills, MCP) through `guarded(policy, ...)`. |
| `hydra/declarative_runtime.py` | Loads `.hydraAgent/` declarative contracts and executes plans under `ApprovalPolicy`. |
| `hydra/providers.py` | Provider registry: env-file parsing, key aliases, client construction. `default_env_dir()` reads the env dir at call time. |
| `hydra/rung_resolver.py` | Resolves configured public providers; discovers models only from the selected local endpoint. |
| `hydra/model_routing.py` | Chooses the rung; `set_resolver()` is the test seam. |
| `hydra/decision_ladder.py` | Configured local/hosted typed-decision ladder (`laya`, `kev`/`llm`, `vision`, `text`, `jev`). |
| `hydra/live_research.py` | Keyless DuckDuckGo (default) or keyed web search + SSRF-guarded page fetch. |
| `hydra/loop.py` | The agent loop (`AgentLoop`, `LoopError`). |
| `hydra/unified_memory.py` | Hybrid sqlite-vec + FTS5 memory store (Linux x86-64 ships optional `hydra/_vendor/sqlite_vec/vec0.so`; other platforms use pip wheel or FTS5 fallback). |
| `hydra/self_audit.py` | Invariant self-audit (`run_self_audit`) for classify → route → execute wiring. |
| `hydra/skill_spine.py` | Discovers and routes trusted local skills (`hydra/schemes/` + `skills/`). |
| `hydra/cli/cmd_*.py` | 19 CLI command modules (`cmd_ask`, `cmd_chat`, `cmd_ops`, `cmd_update`, `cmd_doctor`, `cmd_live`, `cmd_setup`, etc.). |
| `hydra/cli/cmd_ops.py` | `hydra status`, `hydra ops self-check`, `audit`, `locate`, `autonomy`, `trace-bundle`, and `ops` subcommands. |
| `hydra/cli/cmd_update.py` | `hydra update` (prefers latest release tag or `--ref`, falls back to default branch). |
| `hydra/worker_aci.py` / `hydra/worker_sessions.py` | Isolated worker execution sessions and ACI commands. |
| `hydra/proc.py` / `hydra/container_sandbox.py` | Bounded subprocess helpers and rootless Bubblewrap/container sandbox. |
| `core/config.py` | Shared config primitives. |
| `skills/*.py` | 16 runtime tool modules (`fs_read`, `fs_write`, `fs_edit`, `bash`, `http_fetch`, `web_extract`, `browser`, `browse_agent`, etc.). |
| `hydra/schemes/` | 20 materialized `SKILL.md` documents (3 core skills + 17 bundle docs) indexed by `hydra/schemes/index.yaml`. |
| `skills/backs-aios-skills-pub/` | Vendored public skill mirror; `VENDORED.md` pins upstream revision and public adaptations. |
| `tools/` | Wheel verification (`tools/verify_install.py`) and live-model verification (`tools/verify_live_model.py`). |
| `engineering-grounding/` | Portable engineering-principles reference docs (`principles/*.md`). |
| `.hydraAgent/` | Declarative tool contracts, policies (`danger-gates.yaml`, `trust-tiers.yaml`), and playbooks bundled via `setup.py`. |

## Tests

- `hydra/test_*.py` — 199 test modules colocated with the package.
- `tools/test_*.py` — 3 test modules covering live-model verification helpers.
- `conftest.py` (repo root) — autouse fixtures: `offline_resolver` (no live model inference) and hermetic environment isolation (`HYDRA_ENV_DIR`, cleared endpoint/credential/routing vars).

## Commands

- Install (dev/test): `pip install -e ".[test,dev,mcp]" -c constraints.txt`
- Test: `pytest -q`
- Lint: `ruff check .`
- Topology scan: `bash .github/scripts/ip-topology-scan.sh`
- CI: `.github/workflows/ci.yml` — secret scan, unsafe-code scan, topology scan, cross-platform smoke + tests, installed-wheel verification.

## Guard seams worth knowing

- `hydra/test_no_model_provider_secret_literals.py` — provider-agnosticism guard.
- `hydra/test_provider_agnosticism_guard.py` — structural detector (no host, no network, no committed vocabulary).
- `hydra/test_public_scrub_guard.py` — fails if operator paths/hostnames/MACs return to tracked files.
- `hydra/test_public_baseline_hardening.py` — locks `constraints.txt`, safe shell default, Dependabot, and `SECURITY.md`.
- `hydra/test_public_hardening_20261213.py` — locks strict `--approval-policy deny`, honest `status`/`self-check`, `update` release tags, clean help/docs, and community/packaging hygiene.
- `hydra/test_capability_risk_ssot.py` — enforces `hydra.policy.TOOL_RISK` as the single risk authority.

## Community and governance files

- `README.md`, `QUICKSTART.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `PROVENANCE.md`, `NOTICE.md`, `LICENSE.md`.
- `.github/ISSUE_TEMPLATE/{bug_report.md,feature_request.md}`, `.github/PULL_REQUEST_TEMPLATE.md`.

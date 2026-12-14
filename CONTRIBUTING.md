# Contributing to Hydra

Thanks for helping improve Hydra. Keep changes focused, honest, and easy to verify.

## Development setup

```bash
git clone https://github.com/Tcuzzo/HydraAgent_public.git
cd HydraAgent_public
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[test,dev,mcp]" -c constraints.txt
```

## Before you open a pull request

1. **Write a failing test first.** Add a test that reproduces the bug or pins the new behavior before changing runtime code.
2. **Test the real path.** Assert real files, real CLI output, and real policy decisions rather than mocking the seam you changed.
3. **Run the checks locally:**
   ```bash
   pytest -q
   ruff check .
   bash .github/scripts/ip-topology-scan.sh
   ```
4. **Keep secrets and private topology out of the repository.** Never commit API keys, personal home paths, device MAC addresses, or private LAN IP addresses.
5. **Follow the attribution policy.** See [PROVENANCE.md](PROVENANCE.md#project-and-tool-credit): human contributors receive commit authorship credit; coding models and assistants receive tool credit only (`Tool-Used:` trailer, never `Co-Authored-By:`).

## Reporting security issues

Do not open a public issue for exploitable security problems. Use [GitHub Security Advisories](https://github.com/Tcuzzo/HydraAgent_public/security/advisories/new) as described in [SECURITY.md](SECURITY.md).

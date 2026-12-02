# SentinelX AI - Approved Contracts

**Current approved version: `1.1.0`** (see `contracts.lock.json`).
Everything the team builds on top of the agents must follow these files.

| Contract | File | Status | Owners |
|---|---|---|---|
| Agent inputs/outputs (5 agents) | `ai/schemas/outputs.py` | **FROZEN 1.1.0** | Mina + Abdullah |
| Event JSON schema | `contracts/event.schema.json` | pending backend fixes | Abdullah |
| Incident JSON schema | `contracts/incident.schema.json` | pending backend fixes | Abdullah |
| Investigation JSON schema | `contracts/investigation.schema.json` | pending backend fixes | Abdullah |
| Response JSON schema | `contracts/response.schema.json` | pending backend fixes | Abdullah |

Human-readable rules, enums, DB mapping and per-member sheets: `docs/agents/agent-contracts-v1.md`.

## How to use them
```python
from ai.schemas.outputs import LogAnalystOutput, validate_references
```
Run the contract tests: `python -m pytest ai/tests -q`

## How the freeze works
1. `contracts.lock.json` stores a SHA-256 hash of every frozen file and the contract version.
2. CI job `contracts` fails if a frozen file changes without a **higher version** in the lock.
3. `.github/CODEOWNERS` makes the owners approve any PR touching frozen paths. Every other PR merges automatically when CI is green.

## How to change a contract
1. Open an issue: `contract-change: <agent>.<field>` and explain why.
2. Edit the file and its tests.
3. `python scripts/contracts_lock.py update --version <new>` (MAJOR = rename/remove/retype, MINOR = add field or enum value, PATCH = comment only).
4. Update `docs/agents/agent-contracts-v1.md` and the Frontend types.
5. Open the PR. Owners approve. CI must be green.

To freeze more files later: `python scripts/contracts_lock.py update --version 1.2.0 --add contracts/event.schema.json`.



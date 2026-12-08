# Security Policy

## Supported Versions

Active development takes place on the `develop` branch (`Contracts v1.1.0`). Security fixes are applied to the latest state of `develop` and `main`.

| Branch / Version | Supported |
| --- | --- |
| `develop` (latest) | Yes |
| `main` (latest) | Yes |
| Older commits | No |

## Reporting a Vulnerability

Please do **not** open public GitHub issues for suspected security vulnerabilities.

1. Report privately via **GitHub Security Advisories** (`Security / Advisories / Report a vulnerability` on `magic-mina1/SentinelX-AI`), or contact the repository maintainers directly.
2. Include a clear description of the issue, affected component (`apps/api`, `apps/web`, or `ai`), reproduction steps, and potential impact.
3. Allow reasonable time for triage and remediation before public disclosure.

## Security Practices & Scope

- Never commit `.env` files, API keys, JWT secrets, or local SQLite databases (`*.db`).
- All LLM-facing inputs pass through prompt-injection sanitization (`ai/llm_security.py`) and strict schema validation.
- Automated response actions require explicit human-in-the-loop approval before execution.

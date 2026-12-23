# Security Policy

PM-Twin is an experimental open-source engineering prototype.

## Reporting a vulnerability

Please do not publish secrets, credentials, personal data, or sensitive database contents in public issues. Until a dedicated security contact is configured, report suspected vulnerabilities through a private GitHub Security Advisory for this repository.

## Important security notes

- Do not expose the local dashboard to an untrusted network without adding authentication, authorization, transport security, and deployment hardening.
- Do not load untrusted `.joblib` or pickle-based model files. Deserialization may execute arbitrary code.
- Do not commit `.env` files, API keys, passwords, private databases, or machine-identifying operational data.

# Contributing to PM-Twin

Thank you for your interest in PM-Twin.

## Before opening a pull request

1. Open an issue for substantial features or architectural changes.
2. Keep changes focused and explain the engineering reason for them.
3. Do not commit local databases, credentials, virtual environments, generated split datasets, or private logs.
4. Add or update tests for behavioral changes.
5. Run the full test suite:

   ```bash
   python -m unittest discover -s tests -v
   ```

6. Run the public-release preflight check:

   ```bash
   python scripts/check_public_release.py
   ```

## Pull request expectations

- Describe the problem and the proposed solution.
- Include steps to reproduce and verify the change.
- Document changes to model inputs, feature order, thresholds, or simulation assumptions.
- Do not claim real-world predictive performance without an appropriate external validation study.
- Preserve compatibility or clearly document breaking changes.

## Development principles

- Prefer explicit interfaces and type hints.
- Avoid side effects during module import.
- Keep simulation, prediction, persistence, and UI responsibilities separated.
- Treat model artifacts and data provenance as part of the software supply chain.

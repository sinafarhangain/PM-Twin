# Public release checklist

## Repository hygiene

- [ ] No `.venv`, `__pycache__`, bytecode, editor state, or local build output.
- [ ] No SQLite database files or WAL/SHM sidecars.
- [ ] No private logs, backups, archives, credentials, or personal paths.
- [ ] Dataset and model redistribution rights have been checked.
- [ ] Model artifact provenance and compatible package versions are documented.

## Engineering quality

- [ ] All unit tests pass on a clean environment.
- [ ] Stage 2 integration probe passes without changing the user's database.
- [ ] NiceGUI dashboard starts from the documented command.
- [ ] Manual and automatic maintenance flows are smoke-tested.
- [ ] User-selected simulation step count is verified.
- [ ] Legacy entry points are clearly marked or excluded from the primary workflow.

## Release metadata

- [ ] Copyright holder in `LICENSE` is confirmed.
- [ ] Author metadata in `CITATION.cff` is confirmed.
- [ ] `README.md` reflects the exact released code.
- [ ] Version and changelog are updated.
- [ ] GitHub Actions CI passes.

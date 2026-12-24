# CLAUDE.md — PM-Twin

## 1. Project identity

PM-Twin is an experimental engineering prototype for machine-condition monitoring and maintenance-policy simulation. It combines:
- Four simulated CNC machines and synthetic sensor readings.
- A Random Forest model that estimates a failure-risk score.
- Manual and automatic maintenance policies.
- SQLite persistence for runs, readings, alerts, and maintenance events.
- A Persian, right-to-left (RTL) dashboard built with NiceGUI.

This is **not** a production industrial control system. It is not connected to physical PLCs or live factory sensors and must never be presented as safety-critical software.

## 2. First steps in every task

Before editing:
1. Read this file and the relevant parts of `README.md` and `CONTRIBUTING.md`.
2. Inspect the current code, tests, and Git diff. Do not assume the repository still matches an earlier conversation or report.
3. Identify the smallest set of files needed for the task.
4. For non-trivial work, give the user a short plan and list likely affected files before implementation.
5. If the task is ambiguous or could change scientific meaning, persistence, or application behaviour, ask one focused clarification before proceeding.

Do not reformat or rewrite unrelated files. Prefer small, reviewable changes.

## 3. Architecture and important paths

Keep responsibilities separated. The current application entry point is `app/main_nicegui.py`.

| Area | Path / responsibility |
|---|---|
| Dashboard entry point | `app/main_nicegui.py` — NiceGUI UI, shared runtime setup, dashboard presentation |
| Static UI assets | `app/static/` |
| Persistence | `database/repository.py` — SQLite repository |
| Model loading | `services/model_loader.py` — loads the model bundle |
| Simulation orchestration | `services/simulation_controller.py` |
| Simulation logic | `services/simulation_engine.py` |
| Simulator / synthetic machine data | `src/simulator.py` |
| Trained model artifact | `models/model.joblib` |
| Dataset and provenance | `data/README.md`, `data/ai4i2020.csv` |
| Automated tests | `tests/` |
| CI | `.github/workflows/tests.yml` |
| Public-release safety check | `scripts/check_public_release.py` |

Treat this table as a starting map, not a substitute for inspecting the current source. If files move, follow the actual repository structure and update this section only when useful.

The dashboard currently creates one shared engine/controller runtime per NiceGUI server process. Do not introduce per-browser-tab simulation engines or assume multi-process safety without an explicit design and tests.

## 4. Core engineering rules

- Preserve the separation between UI, simulation, model inference, persistence, and maintenance-policy logic.
- Keep module imports free of runtime side effects where practical.
- Use explicit interfaces, type hints, descriptive names, and focused functions.
- Preserve existing public interfaces unless the task explicitly authorizes a breaking change.
- Do not silently change simulation seeds, step counts, thresholds, feature ordering, machine assumptions, or maintenance semantics.
- Do not add a dependency unless it is necessary; explain why and pin it consistently with the project's dependency policy.
- Never load untrusted pickle/joblib model artifacts.
- Use parameterized SQL. Do not build SQL statements by interpolating user-controlled values.
- Keep local state, database connections, and asynchronous controller lifecycle behaviour explicit.

## 5. Scientific and modelling integrity

Scientific correctness is more important than making results look impressive.

- The source dataset is the synthetic **AI4I 2020 Predictive Maintenance Dataset**. Preserve its attribution and licensing notes in `data/README.md`.
- Clearly distinguish simulated data, model estimates, detected failures, maintenance actions, and measured outcomes.
- A risk score or threshold crossing is not proof that a future failure has been predicted.
- Do not label an action “predictive” or “preventive” merely because it was triggered by a high model score. Inspect the event chronology and verify that the action occurred before the failure condition.
- When counting failures and maintenance actions, define the event semantics and avoid double-counting or classifying an already-occurring failure as a successful early intervention.
- Do not claim real-world accuracy, cost savings, reduced downtime, or industrial readiness from synthetic simulation results.
- Do not invent or repeat metrics (including F1, cost, accuracy, or maintenance counts) unless the current code, data split, and reproducible evaluation support them.
- Any change to features, feature order, labels, thresholds, data splitting, model training, or policy evaluation must include appropriate tests and a clear explanation of its effect on comparability.
- If an evaluation flaw is discovered, report it plainly. Do not hide, minimize, or “fix” results to preserve a previous headline.

## 6. NiceGUI, Persian RTL, and UI changes

- Preserve Persian language support and right-to-left layout unless the user explicitly requests otherwise.
- Keep text direction, alignment, number formatting, and component layout consistent across pages.
- Prefer reusable UI helpers over duplicated styling or page-specific hacks.
- For visual changes, inspect the existing dashboard before proposing a redesign. Make the smallest coherent change that satisfies the requested scope.
- Do not introduce a new visual framework or CSS dependency without approval.
- Avoid changing simulation behaviour while working on presentation.
- Check responsive behaviour and empty/loading/error states when relevant.
- Do not remove information or controls merely to simplify the visual design; explain any proposed UX trade-off.

## 7. Data, database, and repository safety

- Treat `data/plant.db`, generated train/test splits, logs, caches, virtual environments, credentials, and backup archives as local-only unless the user explicitly approves otherwise.
- Never delete, reset, overwrite, or migrate the user's real database as part of routine development or testing.
- Database schema changes require a migration/compatibility plan and tests.
- Prefer temporary directories and isolated temporary SQLite databases in integration tests.
- Preserve the repository's existing namespacing and legacy-data protections.
- Never commit secrets, personal data, private operational data, or local database files.
- Before a public release, run `python scripts/check_public_release.py`.

## 8. Tests and verification

Use the project's pinned environment where possible. The README documents Python 3.13.9.

Main test command (run from repository root):

```powershell
python -m unittest discover -s tests -v
```

Dependency consistency check:

```powershell
python -m pip check
```

Public-release preflight:

```powershell
python scripts/check_public_release.py
```

Optional production-model integration probe (requires `models/model.joblib`):

```powershell
python stage2_probe.py
```

Rules:
- Add or update tests for every behavioural change.
- Run the narrow relevant test first, then the full test suite when feasible.
- Do not claim tests passed unless you actually ran them; report the exact command and result.
- If a test cannot run because a model/data artifact or dependency is missing, state that limitation.
- Do not weaken, skip, or delete a failing test merely to get a green run. Explain the failure and propose a proper fix.
- Keep CI compatible with the Python version and runner configured in `.github/workflows/tests.yml`.

## 9. Git workflow and change control

- Never run destructive Git commands such as `reset --hard`, `clean -fd`, or force-push unless the user explicitly asks and the consequences are explained.
- Do not overwrite uncommitted user work.
- Inspect `git status` and `git diff` before and after changes.
- Do not commit or push unless the user explicitly requests it.
- Prefer a focused branch and a small commit for substantial work.
- Summarize changed files, behaviour changes, tests run, and known limitations at the end.

## 10. Efficient use of Claude context

- Start with the task and the relevant files; do not read the entire repository by default.
- Use targeted searches and inspect only the code needed to answer the question.
- Do not repeatedly print large files or entire test logs. Summarize relevant excerpts.
- Avoid broad refactors, speculative abstractions, and unnecessary dependencies.
- For independent investigation, use a subagent only when it will reduce the main context burden; ask it for concise findings and file/line references.
- Keep plans and final summaries concise, factual, and actionable.
- Do not create extra documentation, skills, agents, or configuration files unless they directly support the requested task.

## 11. Expected response format

For implementation tasks, finish with:
1. **What changed** — concise summary.
2. **Files changed** — paths and purpose.
3. **Verification** — exact commands run and results.
4. **Limitations / follow-ups** — anything not verified or still unresolved.

If no code was changed, say so explicitly. Never imply that a change was committed, pushed, deployed, or tested unless that action actually happened.

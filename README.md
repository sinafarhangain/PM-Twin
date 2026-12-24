# PM-Twin

**An AI-driven digital-twin prototype for predictive maintenance and industrial asset monitoring.**

**Created and maintained by Sina Farhangian** · [GitHub: @sinafarhangain](https://github.com/sinafarhangain)

PM-Twin combines a controlled simulation of four virtual CNC machines, a Random Forest-based failure-risk estimator, maintenance policies, SQLite persistence, and a bilingual (Persian RTL / English) NiceGUI dashboard.

> **Project status:** experimental engineering prototype (`0.1.0-alpha`). The current release uses simulated machine data. It is not connected to physical PLCs or live factory sensors and must not be used as a safety-critical or production maintenance system.

## What it does

- Simulates four virtual CNC machines over a user-selected number of steps.
- Generates machine-condition features from simulated temperature, rotational speed, torque, and tool-wear values.
- Uses a pre-trained Random Forest model to estimate a failure-class score.
- Supports manual and automatic maintenance policies in the simulation.
- Persists simulation runs, readings, alerts, and maintenance events in SQLite.
- Provides a local NiceGUI dashboard in Persian (right-to-left) or English, chosen on entry, with a trend chart for the selected machine.

## Architecture

```mermaid
flowchart TD
    UI[Persian / English NiceGUI dashboard] --> C[Async simulation controller]
    C --> E[Simulation engine]
    E --> F[Feature engineering]
    F --> M[Random Forest model]
    E --> R[SQLite repository]
    R --> UI
    E --> P[Manual / automatic maintenance policy]
    P --> E
```

## Current scope and limitations

- The four machines are simulated; sensor values are not currently streamed from physical equipment.
- The model output is a model-derived failure-risk score. Its calibration and transferability to real equipment require further validation.
- The current threshold is a project-specific decision threshold, not a universal industrial standard.
- Remaining useful life (RUL) prediction is not currently implemented.
- PLC, OPC UA, and MQTT integrations are future work.
- The application is designed for a single local server process. Multi-process deployment requires additional coordination and locking.

## Requirements

- Tested with Python 3.13.9. Other Python versions have not yet been verified for this release.
- Runtime dependencies listed in `requirements.txt`.
- The trained model artifact at `models/model.joblib`.
- The original AI4I dataset at `data/ai4i2020.csv` is needed only for data preparation and model-training workflows, not for launching the dashboard when the model artifact is already present.

## Windows installation

From the repository root in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Start the dashboard:

```powershell
python app\main_nicegui.py
```

The local dashboard is served at `http://127.0.0.1:8081` by default.

## Run tests

```powershell
python -m unittest discover -s tests -v
```

Run the Stage 2 integration probe (requires the model artifact):

```powershell
python stage2_probe.py
```

The probe is designed to use a temporary database and should not modify the user's main database.

## Data and model provenance

The project uses the AI4I 2020 Predictive Maintenance Dataset from the UCI Machine Learning Repository. See [`data/README.md`](data/README.md) for attribution and licensing notes.

The serialized model in `models/model.joblib` is a Python pickle-based artifact. Only load model files obtained from a trusted source, and use compatible versions of Python, scikit-learn, NumPy, and joblib. Exact tested dependency versions should be recorded with each tagged release.

## Repository safety

Local SQLite databases, generated train/test splits, logs, caches, virtual environments, credentials, and backup archives should not be committed. Run the pre-publication check before pushing:

```powershell
python scripts\check_public_release.py
```

## Roadmap

- [ ] Reproducible environment and dependency lock
- [ ] Explainable risk analysis and probability calibration
- [ ] Risk-trend analysis
- [ ] Stronger simulation dynamics and scenario validation
- [ ] Remaining useful life research prototype
- [ ] Optional industrial data adapters (e.g. OPC UA / MQTT)
- [x] English interface alongside Persian RTL

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Please open an issue before making large architectural changes.

## Citation

See [`CITATION.cff`](CITATION.cff). The project is currently an engineering prototype; cite the exact tagged version used.

## Author and contact

PM-Twin is created and maintained by **Sina Farhangian**.

- GitHub: [@sinafarhangain](https://github.com/sinafarhangain)
- Email (optional contact): [mohamadsinafarhangian@gmail.com](mailto:mohamadsinafarhangian@gmail.com)

## License

The source code is intended to be released under the Apache License 2.0. See [`LICENSE`](LICENSE). Dataset and third-party asset terms remain separate and must be respected.

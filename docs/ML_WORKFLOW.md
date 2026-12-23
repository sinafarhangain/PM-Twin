# PM-Twin data and model workflow

Run commands from the repository root. The scripts are import-safe and use paths
relative to the project root, so the current working directory does not change
where input and output files are expected.

## 1. Prepare train/test splits

```powershell
python -m src.prepare
```

This reads `data/ai4i2020.csv` and creates the local, Git-ignored files
`data/train.csv` and `data/test.csv` using a stratified 80/20 split with
`random_state=42` by default.

## 2. Explore feature distributions

```powershell
python -m src.eda
```

This reads `data/train.csv` and writes `docs/distributions.png`.

## 3. Train and select a model

```powershell
python -m src.train
```

This compares Logistic Regression and Random Forest using five-fold
stratified cross-validation, evaluates base and engineered feature sets using
the project's cost function, then saves the selected fitted model bundle to
`models/model.joblib`.

## 4. Evaluate the saved model

```powershell
python -m src.evaluate
```

This evaluates the saved model bundle on `data/test.csv` and reports the
confusion matrix, classification report, and permutation feature importance.

## Optional paths and settings

Each script supports `--help`. For example:

```powershell
python -m src.prepare --help
python -m src.train --help
python -m src.eda --help
python -m src.evaluate --help
```

Generated train/test CSV files are intentionally excluded from Git. Keep the
original source dataset and follow its attribution and license requirements.
Training overwrites the model artifact at the selected output path; back up a
known-good model before retraining if you need to preserve it.

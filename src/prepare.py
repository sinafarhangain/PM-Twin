"""Prepare stratified train/test datasets from the original AI4I CSV.

Safe to import: data processing only runs through :func:`main`.
Run from the repository root with ``python -m src.prepare``.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from .features import add_features

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "ai4i2020.csv"
DEFAULT_TRAIN_OUTPUT = PROJECT_ROOT / "data" / "train.csv"
DEFAULT_TEST_OUTPUT = PROJECT_ROOT / "data" / "test.csv"


def prepare_datasets(
    input_path: Path,
    train_output: Path,
    test_output: Path,
    *,
    test_size: float = 0.2,
    random_state: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Create reproducible, stratified train and test CSV files."""
    if not 0.0 < test_size < 1.0:
        raise ValueError("test_size must be between 0 and 1 (exclusive).")
    if not input_path.is_file():
        raise FileNotFoundError(f"Source dataset not found: {input_path}")

    raw = pd.read_csv(input_path)
    required = {"Machine failure", "Type"}
    missing = required.difference(raw.columns)
    if missing:
        raise ValueError(f"Source dataset is missing required columns: {sorted(missing)}")

    print("shape:", raw.shape)
    print("missing:", int(raw.isna().sum().sum()))
    print("failures:", int(raw["Machine failure"].sum()))

    featured = add_features(raw)
    train, test = train_test_split(
        featured,
        test_size=test_size,
        stratify=featured["Machine failure"],
        random_state=random_state,
    )

    train_output.parent.mkdir(parents=True, exist_ok=True)
    test_output.parent.mkdir(parents=True, exist_ok=True)
    train.to_csv(train_output, index=False)
    test.to_csv(test_output, index=False)

    for name, part in (("train", train), ("test", test)):
        print(name, len(part), int(part["Machine failure"].sum()))

    return train, test


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prepare PM-Twin training and test datasets.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Original AI4I CSV path.")
    parser.add_argument("--train-output", type=Path, default=DEFAULT_TRAIN_OUTPUT)
    parser.add_argument("--test-output", type=Path, default=DEFAULT_TEST_OUTPUT)
    parser.add_argument("--test-size", type=float, default=0.2)
    parser.add_argument("--random-state", type=int, default=42)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    prepare_datasets(
        args.input,
        args.train_output,
        args.test_output,
        test_size=args.test_size,
        random_state=args.random_state,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

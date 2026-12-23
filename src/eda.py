"""Generate exploratory feature-distribution plots for PM-Twin.

Safe to import: plotting only runs through :func:`main`.
Run from the repository root with ``python -m src.eda``.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "train.csv"
DEFAULT_OUTPUT = PROJECT_ROOT / "docs" / "distributions.png"
FEATURE_COLUMNS = [
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
    "power_W",
    "temp_diff_K",
    "strain",
]


def generate_distributions(input_path: Path, output_path: Path) -> Path:
    """Save class-conditional distributions for the selected features."""
    if not input_path.is_file():
        raise FileNotFoundError(
            f"EDA input not found: {input_path}. Run `python -m src.prepare` first."
        )
    df = pd.read_csv(input_path)
    required = set(FEATURE_COLUMNS + ["Machine failure", "Type"])
    missing = required.difference(df.columns)
    if missing:
        raise ValueError(f"EDA dataset is missing columns: {sorted(missing)}")

    figure, axes = plt.subplots(2, 3, figsize=(14, 8))
    try:
        for axis, column in zip(axes.flat, FEATURE_COLUMNS):
            for label, name in ((0, "normal"), (1, "failure")):
                axis.hist(
                    df.loc[df["Machine failure"] == label, column],
                    bins=30,
                    density=True,
                    alpha=0.6,
                    label=name,
                )
            axis.set_title(column)
            axis.legend()
        figure.tight_layout()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(output_path, dpi=120)
    finally:
        plt.close(figure)

    print(df.groupby("Type")["Machine failure"].mean())
    print(f"Saved distribution plot: {output_path}")
    return output_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate PM-Twin exploratory plots.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    generate_distributions(args.input, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

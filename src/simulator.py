"""Original PM-Twin physical simulator; import compatibility only was adjusted."""
import numpy as np
import pandas as pd

try:  # package import (src.simulator)
    from .features import add_features
except ImportError:  # legacy direct import when src/ is on sys.path
    from features import add_features

TYPES = np.array(["L", "M", "L", "H"])
WEAR_STEP = {"L": 2, "M": 3, "H": 5}
OSF_LIMIT = {"L": 11000, "M": 12000, "H": 13000}


def make_loads(n_steps, n, seed=7):
    rng = np.random.default_rng(seed)
    torque = rng.normal(40, 10, (n_steps, n)).clip(4, 76)
    rpm = (1540 - 10 * (torque - 40) + rng.normal(0, 130, (n_steps, n))).clip(1170, 2880)
    air = rng.normal(300, 2, (n_steps, n))
    process = air + rng.normal(10, 1, (n_steps, n))
    limits = rng.uniform(200, 240, (n_steps + 1, n))  # tool life
    return torque, rpm, air, process, limits


def sensor_frame(types, torque, rpm, air, process, wear):
    return add_features(pd.DataFrame({
        "Type": types, "Torque [Nm]": torque, "Rotational speed [rpm]": rpm,
        "Air temperature [K]": air, "Process temperature [K]": process,
        "Tool wear [min]": wear}))


def has_failed(df, limit):
    heat = (df["temp_diff_K"] < 8.6) & (df["Rotational speed [rpm]"] < 1380)
    power = (df["power_W"] < 3500) | (df["power_W"] > 9000)
    strain = df["strain"] > df["Type"].map(OSF_LIMIT)
    tool = df["Tool wear [min]"] >= limit
    return (heat | power | strain | tool).to_numpy()

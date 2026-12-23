"""Original PM-Twin engineering feature calculations; formulas unchanged."""
import numpy as np


def add_features(df):
    df = df.copy()
    rad_s = df["Rotational speed [rpm]"] * 2 * np.pi / 60
    df["power_W"] = df["Torque [Nm]"] * rad_s
    df["temp_diff_K"] = df["Process temperature [K]"] - df["Air temperature [K]"]
    df["strain"] = df["Tool wear [min]"] * df["Torque [Nm]"]
    df["type_code"] = df["Type"].map({"L": 0, "M": 1, "H": 2})
    return df

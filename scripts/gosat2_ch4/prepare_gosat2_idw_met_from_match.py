#!/usr/bin/env python3
"""Create an IDW-only GOSAT-2 ACOS met file from the match table."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Dict

import h5py
import numpy as np


def windows_to_posix(path: str) -> str:
    return path.replace("E:\\毕设数据", "/mnt/hgfs/毕设数据").replace("\\", "/")


def idw4_valid(lat0: float, lon0: float, lat: np.ndarray, lon: np.ndarray, field: np.ndarray) -> np.ndarray:
    flat_lat = lat.reshape(-1)
    flat_lon = lon.reshape(-1)
    flat_field = field.reshape((field.shape[0] * field.shape[1],) + field.shape[2:])
    d2 = (flat_lat - lat0) ** 2 + (flat_lon - lon0) ** 2
    field_2d = flat_field.reshape((flat_field.shape[0], -1))
    valid = np.all(np.isfinite(field_2d) & (field_2d > -999000.0), axis=1)
    if np.count_nonzero(valid) < 4:
        raise ValueError("Fewer than 4 valid source points for IDW interpolation")
    nn = np.where(valid)[0][np.argsort(d2[valid])[:4]]
    dd = np.sqrt(d2[nn])
    w = 1.0 / np.maximum(dd, 1.0e-8)
    w = w / np.sum(w)
    return np.tensordot(w, flat_field[nn], axes=(0, 0))


def read_oco_met(path: str) -> Dict[str, np.ndarray]:
    with h5py.File(path, "r") as f:
        return {
            "lat": f["SoundingGeometry/sounding_latitude"][:].astype(np.float64),
            "lon": f["SoundingGeometry/sounding_longitude"][:].astype(np.float64),
            "surface_pressure": f["Meteorology/surface_pressure_met"][:].astype(np.float32),
            "specific_humidity": f["Meteorology/specific_humidity_profile_met"][:].astype(np.float32),
            "temperature": f["Meteorology/temperature_profile_met"][:].astype(np.float32),
            "pressures": f["Meteorology/vector_pressure_levels_met"][:].astype(np.float32),
            "wind_u": f["Meteorology/windspeed_u_met"][:].astype(np.float32),
            "wind_v": f["Meteorology/windspeed_v_met"][:].astype(np.float32),
            "aod": f["Aerosol/aod_total_met"][:].astype(np.float32),
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--match-table", required=True)
    parser.add_argument("--output-met", required=True)
    parser.add_argument("--output-match-table", required=True)
    args = parser.parse_args()

    with open(args.match_table, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fieldnames = list(reader.fieldnames or [])

    n = len(rows)
    met = {
        "specific_humidity": np.zeros((n, 3, 2, 72), dtype=np.float32),
        "specific_humidity_pressures": np.zeros((n, 3, 2, 72), dtype=np.float32),
        "surface_pressure": np.zeros((n, 3, 2), dtype=np.float32),
        "temperature": np.zeros((n, 3, 2, 72), dtype=np.float32),
        "temperature_pressures": np.zeros((n, 3, 2, 72), dtype=np.float32),
        "windspeed_u": np.zeros((n, 3, 2), dtype=np.float32),
        "windspeed_v": np.zeros((n, 3, 2), dtype=np.float32),
    }
    cache: Dict[str, Dict[str, np.ndarray]] = {}

    if "met_aod_total" not in fieldnames:
        fieldnames.append("met_aod_total")
    if "interp_method" not in fieldnames:
        fieldnames.append("interp_method")

    for i, row in enumerate(rows):
        oco_met = windows_to_posix(row["oco_met_file"])
        if oco_met not in cache:
            cache[oco_met] = read_oco_met(oco_met)
        src = cache[oco_met]
        lat0 = float(row["lat"])
        lon0 = float(row["lon"])
        sp = idw4_valid(lat0, lon0, src["lat"], src["lon"], src["surface_pressure"])
        qv = idw4_valid(lat0, lon0, src["lat"], src["lon"], src["specific_humidity"])
        tt = idw4_valid(lat0, lon0, src["lat"], src["lon"], src["temperature"])
        pp = idw4_valid(lat0, lon0, src["lat"], src["lon"], src["pressures"])
        uu = idw4_valid(lat0, lon0, src["lat"], src["lon"], src["wind_u"])
        vv = idw4_valid(lat0, lon0, src["lat"], src["lon"], src["wind_v"])
        aod = float(np.asarray(idw4_valid(lat0, lon0, src["lat"], src["lon"], src["aod"])).reshape(-1)[0])

        met["surface_pressure"][i, :, :] = float(sp)
        met["windspeed_u"][i, :, :] = float(uu)
        met["windspeed_v"][i, :, :] = float(vv)
        for b in range(3):
            for pidx in range(2):
                met["specific_humidity"][i, b, pidx, :] = qv.astype(np.float32)
                met["temperature"][i, b, pidx, :] = tt.astype(np.float32)
                met["specific_humidity_pressures"][i, b, pidx, :] = pp.astype(np.float32)
                met["temperature_pressures"][i, b, pidx, :] = pp.astype(np.float32)

        row["interp_method"] = "idw4|idw4|idw4|idw4|idw4|idw4"
        row["met_aod_total"] = f"{max(aod, 1.0e-6):.10g}"

    out_met = Path(args.output_met)
    out_met.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(out_met, "w") as f:
        g = f.create_group("ecmwf")
        for key, value in met.items():
            g.create_dataset(key, data=value, compression="gzip")

    out_match = Path(args.output_match_table)
    with out_match.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"rows={n}")
    print(f"met={out_met}")
    print(f"match_table={out_match}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Add XCH4 products to GOSAT/GOSAT-2 CH4 profile retrieval outputs."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Iterable

import h5py
import numpy as np


def _as_1d(value: np.ndarray) -> np.ndarray:
    arr = np.asarray(value, dtype=float)
    if arr.ndim == 0:
        return arr.reshape(1)
    if arr.ndim == 1:
        return arr
    return arr[0].reshape(-1)


def _dataset_1d(group: h5py.Group, name: str) -> np.ndarray:
    return _as_1d(group[name][...])


def _layer_operator(n_profile: int, dry: np.ndarray) -> np.ndarray:
    n_layer = min(dry.size, max(1, n_profile - 1))
    dry = dry[:n_layer]
    dry_sum = float(np.sum(dry))
    if not math.isfinite(dry_sum) or dry_sum <= 0.0:
        raise ValueError("Invalid dry-air column sum")

    op = np.zeros(n_profile, dtype=float)
    if n_profile == n_layer:
        op[:n_layer] = dry / dry_sum
    else:
        w = dry / dry_sum
        op[:n_layer] += 0.5 * w
        op[1 : n_layer + 1] += 0.5 * w
    return op


def _write_or_replace(group: h5py.Group, name: str, value: float) -> None:
    if name in group:
        del group[name]
    group.create_dataset(name, data=np.array([value], dtype=np.float64))


def augment_one(path: Path) -> tuple[float, float, float]:
    with h5py.File(path, "r+") as h:
        rr = h["/RetrievalResults"]
        ch4 = _dataset_1d(rr, "ch4_profile")
        ch4_ap = _dataset_1d(rr, "ch4_profile_apriori")
        dry = _dataset_1d(rr, "retrieved_dry_air_column_layer_thickness")
        op = _layer_operator(ch4.size, dry)

        xch4 = float(np.dot(op, ch4))
        xch4_ap = float(np.dot(op, ch4_ap))
        xch4_unc = float("nan")
        if "ch4_profile_covariance_matrix" in rr:
            cov = np.asarray(rr["ch4_profile_covariance_matrix"][...], dtype=float)
            if cov.ndim == 3:
                cov = cov[0]
            if cov.shape[0] >= op.size and cov.shape[1] >= op.size:
                cov = cov[: op.size, : op.size]
                var = float(op @ cov @ op)
                if math.isfinite(var) and var >= 0.0:
                    xch4_unc = math.sqrt(var)

        _write_or_replace(rr, "xch4", xch4)
        _write_or_replace(rr, "xch4_apriori", xch4_ap)
        if math.isfinite(xch4_unc):
            _write_or_replace(rr, "xch4_uncert", xch4_unc)
        return xch4, xch4_ap, xch4_unc


def iter_targets(targets: Iterable[str]) -> Iterable[Path]:
    for target in targets:
        path = Path(target)
        if path.is_dir():
            yield from sorted(path.glob("*.h5"))
        else:
            yield path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("targets", nargs="+", help="CH4 retrieval HDF files or directories")
    args = parser.parse_args()

    n_ok = 0
    n_fail = 0
    for path in iter_targets(args.targets):
        try:
            xch4, xch4_ap, xch4_unc = augment_one(path)
            print(
                f"OK {path} xch4={xch4:.10e} "
                f"xch4_apriori={xch4_ap:.10e} xch4_uncert={xch4_unc:.10e}"
            )
            n_ok += 1
        except Exception as exc:
            print(f"FAIL {path} {exc}")
            n_fail += 1
    print(f"done ok={n_ok} fail={n_fail}")


if __name__ == "__main__":
    main()

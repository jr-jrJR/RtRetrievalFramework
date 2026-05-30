#!/usr/bin/env python3
"""Create a CH4-ready copy of the RtRetrievalFramework GOSAT static file."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import h5py
import numpy as np


DEFAULT_INPUT = Path(__file__).resolve().parent / "input/gosat/input/l2_gosat_static_input.h5"
DEFAULT_OUTPUT = Path(
    "/mnt/hgfs/毕设数据/gosat2_download_work/xianghe_pm1_fts2_l1b_swir/"
    "prepared_for_rtrf/l2_gosat_static_input_ch4_ocfp.h5"
)
CH4_WINDOW = (5986.0, 6136.6)
CO2_WCO2_WINDOW = (6180.0, 6260.0)


def _resample_profile(profile: np.ndarray, nlev: int) -> np.ndarray:
    arr = np.asarray(profile, dtype=float).reshape(-1)
    if arr.size == nlev:
        return arr
    src_x = np.linspace(0.0, 1.0, arr.size)
    dst_x = np.linspace(0.0, 1.0, nlev)
    return np.interp(dst_x, src_x, arr)


def _scaled_ch4_covariance(h: h5py.File) -> np.ndarray:
    co2_cov = np.asarray(h["/Gas/CO2/covariance"][...], dtype=float)
    if co2_cov.ndim != 2 or co2_cov.shape[0] != co2_cov.shape[1]:
        raise ValueError("/Gas/CO2/covariance must be a square matrix")

    nlev = co2_cov.shape[0]
    co2_ref = _resample_profile(h["/Reference_Atmosphere/Gas/CO2/vmr"][...], nlev)
    ch4_ref = _resample_profile(h["/Reference_Atmosphere/Gas/CH4/vmr"][...], nlev)

    co2_std = np.sqrt(np.maximum(np.diag(co2_cov), 0.0))
    denom = np.outer(co2_std, co2_std)
    corr = np.zeros_like(co2_cov)
    np.divide(co2_cov, denom, out=corr, where=denom > 0.0)
    corr = np.clip(corr, -1.0, 1.0)

    ratio = np.divide(ch4_ref, co2_ref, out=np.full(nlev, np.nan), where=co2_ref != 0.0)
    if not np.all(np.isfinite(ratio)):
        finite = ratio[np.isfinite(ratio)]
        if finite.size == 0:
            raise ValueError("Could not derive finite CH4/CO2 reference VMR ratios")
        ratio = np.where(np.isfinite(ratio), ratio, float(np.nanmedian(finite)))

    ch4_std = co2_std * ratio
    cov = corr * np.outer(ch4_std, ch4_std)
    cov = 0.5 * (cov + cov.T)
    return cov


def _replace_dataset(group: h5py.Group, name: str, data: np.ndarray) -> h5py.Dataset:
    if name in group:
        del group[name]
    return group.create_dataset(name, data=data)


def _l1b_number_pixel(l1b_file: Path | None) -> np.ndarray | None:
    if l1b_file is None:
        return None
    with h5py.File(l1b_file, "r") as h:
        return np.array(
            [
                h["/SoundingSpectra/radiance_o2"].shape[-1],
                h["/SoundingSpectra/radiance_weak_co2"].shape[-1],
                h["/SoundingSpectra/radiance_strong_co2"].shape[-1],
            ],
            dtype=np.int32,
        )


def prepare_static(
    input_static: Path,
    output_static: Path,
    overwrite: bool,
    l1b_file: Path | None,
    window_mode: str,
) -> None:
    if not input_static.exists():
        raise FileNotFoundError(input_static)
    if output_static.exists() and not overwrite:
        raise FileExistsError(f"{output_static} exists; pass --overwrite to replace it")

    output_static.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(input_static, output_static)

    with h5py.File(output_static, "r+") as h:
        gas = h.require_group("Gas")
        ch4 = gas.require_group("CH4")
        ds = _replace_dataset(ch4, "covariance", _scaled_ch4_covariance(h))
        ds.attrs["source"] = "Scaled from /Gas/CO2/covariance preserving correlation"

        npx = _l1b_number_pixel(l1b_file)
        if npx is not None:
            h["/Instrument/Dispersion/number_pixel"][...] = npx

        if window_mode != "unchanged":
            win = h["/Spectral_Window/microwindow"]
            data = win[...]
            if data.shape[0] < 2 or data.shape[-1] != 2:
                raise ValueError("/Spectral_Window/microwindow has an unexpected shape")
            if window_mode == "ch4":
                data[1, 0, 0] = CH4_WINDOW[0]
                data[1, 0, 1] = CH4_WINDOW[1]
            elif window_mode == "co2":
                data[1, 0, 0] = CO2_WCO2_WINDOW[0]
                data[1, 0, 1] = CO2_WCO2_WINDOW[1]
            else:
                raise ValueError(f"Unsupported window mode: {window_mode}")
            win[...] = data


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-static", default=str(DEFAULT_INPUT))
    parser.add_argument("--output-static", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--l1b-file", default=None)
    parser.add_argument("--window-mode", choices=["ch4", "co2", "unchanged"], default="ch4")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    prepare_static(
        Path(args.input_static),
        Path(args.output_static),
        args.overwrite,
        Path(args.l1b_file) if args.l1b_file else None,
        args.window_mode,
    )
    print(f"wrote {args.output_static}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Plot Xianghe fixed-TCWV-ref retrievals against TCCON Xianghe XCO2."""

from __future__ import annotations

import csv
import math
import os
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
import numpy as np

def get_nfd_safe_path(path_str: str) -> Path:
    # Try NFC directly
    path = Path(path_str)
    if path.exists():
        return path
    
    # Try NFD normalization
    nfd_str = unicodedata.normalize('NFD', path_str)
    nfd_path = Path(nfd_str)
    if nfd_path.exists():
        return nfd_path
        
    # Resolve sub-components
    parts = Path(path_str).parts
    if not parts:
        return path
    current = Path(parts[0])
    for part in parts[1:]:
        found = False
        if current.exists():
            part_nfc = unicodedata.normalize('NFC', part)
            part_nfd = unicodedata.normalize('NFD', part)
            try:
                for item in os.listdir(current):
                    item_normalized = unicodedata.normalize('NFC', item)
                    if item_normalized == part_nfc or item_normalized == part_nfd or item == part:
                        current = current / item
                        found = True
                        break
            except Exception:
                pass
        if not found:
            current = current / part
    return current

# Resolve Workspace
default_workdir = "/mnt/hgfs/毕设数据/香河反演_fixedTCWV_ref"
workdir_raw = os.environ.get("WORKDIR", default_workdir)
WORKDIR = get_nfd_safe_path(workdir_raw)

# Resolve TCCON
default_tccon_dir = "/mnt/hgfs/毕设数据/TCCON_Xianghe整理"
tccon_dir_raw = os.environ.get("TCCON_DIR", default_tccon_dir)
TCCON_DIR = get_nfd_safe_path(tccon_dir_raw)

TCCON_DAILY = get_nfd_safe_path(os.environ.get("TCCON_DAILY_CSV", str(TCCON_DIR / "TCCON_Xianghe_daily_mean_20180614_20241231.csv")))
TCCON_CORE = get_nfd_safe_path(os.environ.get("TCCON_CORE_CSV", str(TCCON_DIR / "TCCON_Xianghe_core_observations_20180614_20241231.csv")))

# Resolve Output Files
OCO_SUMMARY = WORKDIR / "xianghe_nearest_3_fixed_tcwv_ref_retrieval_summary.csv"
MAX_DISTANCE_KM = 100.0

OUT_PNG = WORKDIR / "xianghe_fixed_tcwv_ref_tccon_xco2_compare_clean_mean_400_435_dist_lt100km.png"
OUT_SVG = WORKDIR / "xianghe_fixed_tcwv_ref_tccon_xco2_compare_clean_mean_400_435_dist_lt100km.svg"
OUT_MATCH = WORKDIR / "xianghe_fixed_tcwv_ref_tccon_daily_match_clean_mean_dist_lt100km.csv"
OUT_REPORT = WORKDIR / "xianghe_fixed_tcwv_ref_tccon_compare_clean_mean_dist_lt100km_report.md"
OUT_CLEAN_POINTS = WORKDIR / "xianghe_fixed_tcwv_ref_clean_points_400_435_dist_lt100km.csv"


def chinese_font() -> FontProperties:
    candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/arphic/uming.ttc",
    ]
    for path in candidates:
        if Path(path).exists():
            return FontProperties(fname=path)
    return FontProperties()


FONT = chinese_font()
TITLE_SIZE = 22
LABEL_SIZE = 18
TICK_SIZE = 15
LEGEND_SIZE = 14
LEGEND_FONT = chinese_font()
LEGEND_FONT.set_size(LEGEND_SIZE)


def as_float(value: object) -> float:
    try:
        return float(value)
    except Exception:
        return math.nan


def read_csv(path: Path) -> list[dict[str, str]]:
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            with path.open(newline="", encoding=encoding) as f:
                return list(csv.DictReader(f))
        except UnicodeDecodeError:
            continue
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        return list(csv.DictReader(f))


def parse_oco_time(sounding_id: str) -> datetime:
    return datetime.strptime(str(sounding_id)[:14], "%Y%m%d%H%M%S")


def mean(values: list[float]) -> float:
    arr = np.asarray(values, dtype=float)
    arr = arr[np.isfinite(arr)]
    return float(np.nanmean(arr)) if arr.size else math.nan


def std(values: list[float]) -> float:
    arr = np.asarray(values, dtype=float)
    arr = arr[np.isfinite(arr)]
    return float(np.nanstd(arr, ddof=1)) if arr.size > 1 else math.nan


def read_oco_rows() -> list[dict[str, object]]:
    rows = read_csv(OCO_SUMMARY)
    out: list[dict[str, object]] = []
    for row in rows:
        item: dict[str, object] = dict(row)
        item["time"] = parse_oco_time(str(row["sounding_id"]))
        item["date"] = item["time"].date().isoformat()
        item["xco2"] = as_float(row.get("xco2_ppm"))
        item["xco2_uncert"] = as_float(row.get("xco2_uncert_ppm"))
        item["distance_km_float"] = as_float(row.get("distance_km"))
        if math.isfinite(float(item["distance_km_float"])) and float(item["distance_km_float"]) < MAX_DISTANCE_KM:
            out.append(item)
    return out


def aggregate_oco(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    groups: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        groups[str(row["granule"])].append(row)

    out: list[dict[str, object]] = []
    for granule, items in sorted(groups.items(), key=lambda kv: min(r["time"] for r in kv[1])):  # type: ignore[arg-type]
        hdf = [r for r in items if r["status"] == "hdf_output"]
        good = [r for r in hdf if r["quality"] == "good"]
        valid_good = [r for r in good if 400.0 <= float(r["xco2"]) <= 435.0]
        out_of_range_good = [r for r in good if not (400.0 <= float(r["xco2"]) <= 435.0)]
        bad = [r for r in hdf if r["quality"] == "bad"]
        hard = [r for r in items if r["status"] == "hard_fail_error_file"]
        pending = [r for r in items if r["status"] == "not_started_or_missing"]
        out.append(
            {
                "granule": granule,
                "time": min(r["time"] for r in items),
                "date": min(r["time"] for r in items).date().isoformat(),
                "n_selected": len(items),
                "n_hdf": len(hdf),
                "n_good": len(good),
                "n_good_400_435": len(valid_good),
                "n_good_outside_400_435": len(out_of_range_good),
                "n_bad": len(bad),
                "n_hard_fail": len(hard),
                "n_pending": len(pending),
                "distance_min_km": mean([float(r["distance_km_float"]) for r in items]),
                "oco3_good_mean": mean([float(r["xco2"]) for r in good]),
                "oco3_good_std": std([float(r["xco2"]) for r in good]),
                "oco3_good_400_435_mean": mean([float(r["xco2"]) for r in valid_good]),
                "oco3_good_400_435_std": std([float(r["xco2"]) for r in valid_good]),
                "oco3_plot_mean": mean([float(r["xco2"]) for r in valid_good]),
                "oco3_plot_std": std([float(r["xco2"]) for r in valid_good]),
                "oco3_bad_mean": mean([float(r["xco2"]) for r in bad]),
                "oco3_out_of_range_good_mean": mean([float(r["xco2"]) for r in out_of_range_good]),
                "oco3_all_hdf_mean": mean([float(r["xco2"]) for r in hdf]),
            }
        )
    return out


def read_tccon_daily() -> list[dict[str, object]]:
    with TCCON_DAILY.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    out: list[dict[str, object]] = []
    for row in rows:
        out.append(
            {
                "date": row["date_utc"],
                "time": datetime.strptime(row["date_utc"], "%Y-%m-%d"),
                "xco2_mean": as_float(row["xco2_mean"]),
                "xco2_std": as_float(row.get("xco2_std")),
                "xco2_error_mean": as_float(row.get("xco2_error_mean")),
                "n_obs": int(float(row["n_obs"])) if row.get("n_obs") else 0,
            }
        )
    return out


def read_tccon_core_window(start: datetime, end: datetime) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    with TCCON_CORE.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            dt = datetime.fromisoformat(row["datetime_utc"].replace("+00:00", ""))
            if start <= dt <= end:
                rows.append({"time": dt, "xco2": as_float(row["xco2"])})
    return rows


def write_match(oco: list[dict[str, object]], tccon_daily: list[dict[str, object]]) -> list[dict[str, object]]:
    daily = {r["date"]: r for r in tccon_daily}
    rows: list[dict[str, object]] = []
    for row in oco:
        d = daily.get(row["date"])
        out = dict(row)
        out["time_iso"] = row["time"].isoformat(sep=" ")  # type: ignore[union-attr]
        if d:
            out["tccon_daily_xco2_mean"] = d["xco2_mean"]
            out["tccon_daily_xco2_std"] = d["xco2_std"]
            out["tccon_daily_n_obs"] = d["n_obs"]
            out["oco3_minus_tccon_daily"] = as_float(row["oco3_plot_mean"]) - as_float(d["xco2_mean"])
            out["oco3_good_mean_minus_tccon_daily"] = as_float(row["oco3_good_mean"]) - as_float(d["xco2_mean"])
            out["oco3_good_400_435_minus_tccon_daily"] = (
                as_float(row["oco3_good_400_435_mean"]) - as_float(d["xco2_mean"])
            )
        else:
            out["tccon_daily_xco2_mean"] = math.nan
            out["tccon_daily_xco2_std"] = math.nan
            out["tccon_daily_n_obs"] = 0
            out["oco3_minus_tccon_daily"] = math.nan
            out["oco3_good_mean_minus_tccon_daily"] = math.nan
            out["oco3_good_400_435_minus_tccon_daily"] = math.nan
        rows.append(out)

    keys = [
        "time_iso",
        "date",
        "granule",
        "n_selected",
        "n_hdf",
        "n_good",
        "n_good_400_435",
        "n_good_outside_400_435",
        "n_bad",
        "n_hard_fail",
        "n_pending",
        "oco3_plot_mean",
        "oco3_plot_std",
        "oco3_good_mean",
        "oco3_good_std",
        "oco3_good_400_435_mean",
        "oco3_out_of_range_good_mean",
        "oco3_bad_mean",
        "oco3_all_hdf_mean",
        "tccon_daily_xco2_mean",
        "tccon_daily_xco2_std",
        "tccon_daily_n_obs",
        "oco3_minus_tccon_daily",
        "oco3_good_mean_minus_tccon_daily",
        "oco3_good_400_435_minus_tccon_daily",
    ]
    with OUT_MATCH.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return rows


def write_clean_points(rows: list[dict[str, object]]) -> None:
    clean = [
        r
        for r in rows
        if r.get("quality") == "good"
        and math.isfinite(as_float(r.get("xco2")))
        and 400.0 <= as_float(r.get("xco2")) <= 435.0
    ]
    keys = [
        "granule",
        "rank",
        "sounding_id",
        "date",
        "xco2_ppm",
        "xco2_uncert_ppm",
        "distance_km",
        "aod_total",
        "outcome_flag",
        "iterations",
    ]
    with OUT_CLEAN_POINTS.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(clean)


def plot(
    oco_rows: list[dict[str, object]],
    tccon_daily: list[dict[str, object]],
    tccon_core: list[dict[str, object]],
    match_rows: list[dict[str, object]],
) -> None:
    fig, (ax, ax_diff) = plt.subplots(
        2,
        1,
        figsize=(13.5, 8.0),
        sharex=True,
        gridspec_kw={"height_ratios": [4.5, 1.5], "hspace": 0.08},
    )

    ax.axhspan(400, 435, color="#d9ead3", alpha=0.42, label="400-435 ppm 有效范围")
    ax.axhline(400, color="#5b8f50", linewidth=1.0, alpha=0.85)
    ax.axhline(435, color="#5b8f50", linewidth=1.0, alpha=0.85)

    daily = [r for r in tccon_daily if 2023 <= r["time"].year <= 2024]  # type: ignore[union-attr]
    ax.plot(
        [r["time"] for r in daily],
        [r["xco2_mean"] for r in daily],
        color="#5a5a5a",
        linewidth=1.05,
        alpha=0.65,
        label="TCCON 日均值",
        zorder=1,
    )
    if tccon_core:
        ax.scatter(
            [r["time"] for r in tccon_core],
            [r["xco2"] for r in tccon_core],
            s=7,
            color="#9b9b9b",
            alpha=0.16,
            linewidths=0,
            label="TCCON 单次观测",
            zorder=0,
        )

    good_plot = [r for r in oco_rows if math.isfinite(as_float(r["oco3_plot_mean"]))]
    if good_plot:
        yerr = [as_float(r["oco3_plot_std"]) if math.isfinite(as_float(r["oco3_plot_std"])) else 0.0 for r in good_plot]
        ax.errorbar(
            [r["time"] for r in good_plot],
            [r["oco3_plot_mean"] for r in good_plot],
            yerr=yerr,
            fmt="o",
            ms=8,
            color="#0072b2",
            ecolor="#0072b2",
            elinewidth=0.9,
            capsize=2,
            markeredgecolor="white",
            markeredgewidth=0.75,
            label="OCO-3 日均值",
            zorder=4,
        )

    ax.set_ylim(390, 440)
    ax.set_ylabel("XCO2（ppm）", fontproperties=FONT, fontsize=LABEL_SIZE)
    ax.set_title("香河 OCO-3 日均反演结果与 TCCON 对比", fontproperties=FONT, fontsize=TITLE_SIZE, pad=14)
    ax.grid(True, axis="y", alpha=0.25)
    ax.legend(loc="upper left", ncol=2, prop=LEGEND_FONT, frameon=True)
    ax.tick_params(axis="both", labelsize=TICK_SIZE)

    diffs = [
        r
        for r in match_rows
        if math.isfinite(as_float(r.get("oco3_good_400_435_minus_tccon_daily")))
        and math.isfinite(as_float(r.get("oco3_plot_mean")))
    ]
    if diffs:
        ax_diff.axhline(0, color="#333333", linewidth=1.0)
        ax_diff.scatter(
            [datetime.fromisoformat(str(r["time_iso"])) for r in diffs],
            [as_float(r["oco3_good_400_435_minus_tccon_daily"]) for r in diffs],
            s=60,
            color="#0072b2",
            alpha=0.9,
            edgecolors="white",
            linewidths=0.45,
            label="OCO-3 有效日均值 - TCCON 日均值",
        )
        ax_diff.set_ylim(-18, 18)
    ax_diff.set_ylabel("差值（ppm）", fontproperties=FONT, fontsize=LABEL_SIZE)
    ax_diff.set_xlabel("日期", fontproperties=FONT, fontsize=LABEL_SIZE)
    ax_diff.grid(True, alpha=0.22)
    ax_diff.tick_params(axis="both", labelsize=TICK_SIZE)

    locator = mdates.MonthLocator(bymonth=[1, 4, 7, 10])
    ax_diff.xaxis.set_major_locator(locator)
    ax_diff.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    fig.subplots_adjust(left=0.09, right=0.985, top=0.91, bottom=0.09, hspace=0.08)
    fig.savefig(OUT_PNG, dpi=220)
    fig.savefig(OUT_SVG)
    plt.close(fig)


def write_report(match_rows: list[dict[str, object]], oco_rows: list[dict[str, object]], tccon_core: list[dict[str, object]]) -> None:
    valid_diffs = np.asarray(
        [
            as_float(r.get("oco3_good_400_435_minus_tccon_daily"))
            for r in match_rows
            if math.isfinite(as_float(r.get("oco3_good_400_435_minus_tccon_daily")))
        ],
        dtype=float,
    )
    all_good_diffs = np.asarray(
        [
            as_float(r.get("oco3_good_mean_minus_tccon_daily"))
            for r in match_rows
            if math.isfinite(as_float(r.get("oco3_good_mean_minus_tccon_daily")))
        ],
        dtype=float,
    )
    good_overpasses = sum(1 for r in oco_rows if r["n_good"] > 0)
    valid_overpasses = sum(1 for r in oco_rows if r["n_good_400_435"] > 0)
    outside_good = sum(int(r["n_good_outside_400_435"]) for r in oco_rows)
    total_hdf = sum(int(r["n_hdf"]) for r in oco_rows)
    hard_fail = sum(int(r["n_hard_fail"]) for r in oco_rows)
    lines = [
        "# Xianghe fixed-TCWV-ref cleaned point mean vs TCCON (distance < 100 km)",
        "",
        f"- distance filter: `< {MAX_DISTANCE_KM:.0f} km`",
        f"- OCO-3 overpasses: `{len(oco_rows)}`",
        f"- HDF outputs: `{total_hdf}`",
        f"- hard fail / error files: `{hard_fail}`",
        f"- overpasses with at least one good retrieval: `{good_overpasses}`",
        f"- overpasses with good retrieval in 400-435 ppm: `{valid_overpasses}`",
        f"- individual good retrievals outside 400-435 ppm: `{outside_good}`",
        "- averaging rule: first remove single-point good retrievals outside `400-435 ppm`, then average by overpass",
        f"- TCCON observations in OCO-3 date span: `{len(tccon_core)}`",
        f"- matched same-day valid OCO-3/TCCON rows: `{valid_diffs.size}`",
    ]
    if valid_diffs.size:
        lines.extend(
            [
                f"- mean valid OCO-3 minus TCCON daily: `{float(np.nanmean(valid_diffs)):.3f}` ppm",
                f"- median valid OCO-3 minus TCCON daily: `{float(np.nanmedian(valid_diffs)):.3f}` ppm",
                f"- std valid OCO-3 minus TCCON daily: `{float(np.nanstd(valid_diffs, ddof=1)):.3f}` ppm",
            ]
        )
    if all_good_diffs.size:
        lines.append(
            f"- mean all-good OCO-3 minus TCCON daily before 400-435 filtering: `{float(np.nanmean(all_good_diffs)):.3f}` ppm"
        )
    OUT_REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    if not OCO_SUMMARY.exists():
        print(f"ERROR: Summary file does not exist: {OCO_SUMMARY}", file=sys.stderr)
        sys.exit(1)
        
    oco_point_rows = read_oco_rows()
    write_clean_points(oco_point_rows)
    oco_overpasses = aggregate_oco(oco_point_rows)
    tccon_daily = read_tccon_daily()
    start = min(r["time"] for r in oco_overpasses) - timedelta(days=3)
    end = max(r["time"] for r in oco_overpasses) + timedelta(days=3)
    tccon_core = read_tccon_core_window(start, end)
    match_rows = write_match(oco_overpasses, tccon_daily)
    plot(oco_overpasses, tccon_daily, tccon_core, match_rows)
    write_report(match_rows, oco_overpasses, tccon_core)
    print(f"wrote {OUT_PNG}")
    print(f"wrote {OUT_SVG}")
    print(f"wrote {OUT_MATCH}")
    print(f"wrote {OUT_REPORT}")
    print(f"wrote {OUT_CLEAN_POINTS}")
    print(f"oco_overpasses={len(oco_overpasses)} tccon_obs_window={len(tccon_core)}")


if __name__ == "__main__":
    main()

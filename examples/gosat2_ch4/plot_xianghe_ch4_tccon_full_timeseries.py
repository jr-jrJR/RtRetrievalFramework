#!/usr/bin/env python3
"""Plot GOSAT-2 Xianghe CH4 daily retrievals with all Xianghe TCCON XCH4 data."""

from __future__ import annotations

import csv
import math
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
import numpy as np


HERE = Path(__file__).resolve().parent
TCCON_DIR = Path("/mnt/hgfs/毕设数据/TCCON_Xianghe整理")

DAILY_MATCH = HERE / "gosat2_xianghe_nearest3_by_date_daily_tccon_match.csv"
TCCON_DAILY = TCCON_DIR / "TCCON_Xianghe_daily_mean_20180614_20241231.csv"
TCCON_CORE = TCCON_DIR / "TCCON_Xianghe_core_observations_20180614_20241231.csv"

OUT_PNG = HERE / "gosat2_xianghe_nearest3_by_date_xch4_tccon_full_timeseries.png"
OUT_SVG = HERE / "gosat2_xianghe_nearest3_by_date_xch4_tccon_full_timeseries.svg"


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
        if value is None or str(value).strip() == "":
            return math.nan
        return float(value)
    except Exception:
        return math.nan


def read_csv(path: Path) -> list[dict[str, str]]:
    for encoding in ("utf-8-sig", "gb18030", "utf-8"):
        try:
            with path.open(newline="", encoding=encoding) as f:
                return list(csv.DictReader(f))
        except UnicodeDecodeError:
            continue
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        return list(csv.DictReader(f))


def parse_date(value: str) -> datetime:
    return datetime.strptime(value.strip(), "%Y-%m-%d")


def parse_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.strip().replace("Z", "+00:00")).replace(tzinfo=None)


def read_daily_match() -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for row in read_csv(DAILY_MATCH):
        ret = as_float(row.get("retrieval_xch4_mean"))
        if not math.isfinite(ret):
            continue
        item: dict[str, object] = dict(row)
        item["time"] = parse_date(row["date_utc"])
        item["retrieval_xch4_mean"] = ret
        item["retrieval_xch4_std"] = as_float(row.get("retrieval_xch4_std"))
        item["retrieval_count"] = int(as_float(row.get("retrieval_count")) or 0)
        item["tccon_xch4_mean"] = as_float(row.get("tccon_xch4_mean"))
        item["retrieval_minus_tccon_ppb"] = as_float(row.get("retrieval_minus_tccon_ppb"))
        return_count = int(as_float(row.get("retrieval_count")) or 0)
        item["label_count"] = return_count
        out.append(item)
    return out


def read_tccon_daily() -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for row in read_csv(TCCON_DAILY):
        xch4 = as_float(row.get("xch4_mean"))
        if not math.isfinite(xch4):
            continue
        out.append(
            {
                "time": parse_date(row["date_utc"]),
                "xch4_mean": xch4,
                "xch4_error_mean": as_float(row.get("xch4_error_mean")),
                "n_obs": int(as_float(row.get("n_obs")) or 0),
            }
        )
    return out


def read_tccon_core() -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for row in read_csv(TCCON_CORE):
        xch4 = as_float(row.get("xch4"))
        if not math.isfinite(xch4):
            continue
        try:
            time = parse_datetime(row["datetime_utc"])
        except Exception:
            continue
        out.append({"time": time, "xch4": xch4})
    return out


def finite(values: list[float]) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    return arr[np.isfinite(arr)]


def plot() -> None:
    retrieval = read_daily_match()
    tccon_daily = read_tccon_daily()
    tccon_core = read_tccon_core()
    retrieval_years = sorted({r["time"].year for r in retrieval})  # type: ignore[union-attr]
    start_year = retrieval_years[0]
    end_year = retrieval_years[-1]
    start_time = datetime(start_year, 1, 1)
    end_time = datetime(end_year, 12, 31, 23, 59, 59)
    tccon_daily = [r for r in tccon_daily if start_time <= r["time"] <= end_time]  # type: ignore[operator]
    tccon_core = [r for r in tccon_core if start_time <= r["time"] <= end_time]  # type: ignore[operator]

    fig, (ax, ax_diff) = plt.subplots(
        2,
        1,
        figsize=(13.5, 8.0),
        sharex=True,
        gridspec_kw={"height_ratios": [4.5, 1.5], "hspace": 0.08},
    )

    ax.plot(
        [r["time"] for r in tccon_daily],
        [r["xch4_mean"] for r in tccon_daily],
        color="#5a5a5a",
        linewidth=1.05,
        alpha=0.65,
        label="TCCON 日均值",
        zorder=1,
    )
    ax.scatter(
        [r["time"] for r in tccon_core],
        [r["xch4"] for r in tccon_core],
        s=7,
        color="#9b9b9b",
        alpha=0.16,
        linewidths=0,
        label="TCCON 单次观测",
        zorder=0,
    )

    yerr = [
        float(r["retrieval_xch4_std"]) if math.isfinite(as_float(r["retrieval_xch4_std"])) else 0.0
        for r in retrieval
    ]
    ax.errorbar(
        [r["time"] for r in retrieval],
        [r["retrieval_xch4_mean"] for r in retrieval],
        yerr=yerr,
        fmt="o",
        ms=8,
        color="#0072b2",
        ecolor="#0072b2",
        elinewidth=0.9,
        capsize=2,
        markeredgecolor="white",
        markeredgewidth=0.75,
        label="GOSAT-2 日均值",
        zorder=4,
    )

    for row in retrieval:
        ax.annotate(
            str(row["label_count"]),
            (row["time"], row["retrieval_xch4_mean"]),
            xytext=(0, 9),
            textcoords="offset points",
            ha="center",
            fontsize=9,
            color="#00598a",
        )

    yvals = finite(
        [float(r["xch4_mean"]) for r in tccon_daily]
        + [float(r["xch4"]) for r in tccon_core]
        + [float(r["retrieval_xch4_mean"]) for r in retrieval]
    )
    ymin = max(1.55, float(np.nanpercentile(yvals, 0.2)) - 0.02)
    ymax = min(2.08, float(np.nanpercentile(yvals, 99.8)) + 0.02)
    ymin = min(ymin, min(float(r["retrieval_xch4_mean"]) for r in retrieval) - 0.025)
    ax.set_ylim(ymin, ymax)
    ax.set_ylabel("XCH4（ppm）", fontproperties=FONT, fontsize=LABEL_SIZE)
    ax.set_title("香河 GOSAT-2 CH4 日均反演结果与 TCCON 对比", fontproperties=FONT, fontsize=TITLE_SIZE, pad=14)
    ax.grid(True, axis="y", alpha=0.25)
    ax.legend(loc="upper left", ncol=2, prop=LEGEND_FONT, frameon=True)
    ax.tick_params(axis="both", labelsize=TICK_SIZE)

    diffs = [r for r in retrieval if math.isfinite(as_float(r["retrieval_minus_tccon_ppb"]))]
    ax_diff.axhline(0, color="#333333", linewidth=1.0)
    ax_diff.scatter(
        [r["time"] for r in diffs],
        [r["retrieval_minus_tccon_ppb"] for r in diffs],
        s=60,
        color="#0072b2",
        alpha=0.9,
        edgecolors="white",
        linewidths=0.45,
        label="GOSAT-2 日均值 - TCCON 日均值",
    )
    if diffs:
        max_abs = max(abs(float(r["retrieval_minus_tccon_ppb"])) for r in diffs)
        limit = max(120.0, math.ceil(max_abs / 50.0) * 50.0)
        ax_diff.set_ylim(-limit * 1.08, limit * 0.35)

    ax_diff.set_ylabel("差值（ppb）", fontproperties=FONT, fontsize=LABEL_SIZE)
    ax_diff.set_xlabel("日期", fontproperties=FONT, fontsize=LABEL_SIZE)
    ax_diff.grid(True, alpha=0.22)
    ax_diff.tick_params(axis="both", labelsize=TICK_SIZE)
    ax_diff.legend(loc="lower left", prop=LEGEND_FONT, frameon=True)

    locator = mdates.MonthLocator(bymonth=[1, 4, 7, 10])
    ax_diff.xaxis.set_major_locator(locator)
    ax_diff.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.set_xlim(start_time, end_time)
    fig.subplots_adjust(left=0.09, right=0.985, top=0.91, bottom=0.09, hspace=0.08)
    fig.savefig(OUT_PNG, dpi=220)
    fig.savefig(OUT_SVG)
    plt.close(fig)

    matched = len(diffs)
    print(f"wrote {OUT_PNG}")
    print(f"wrote {OUT_SVG}")
    print(f"retrieval_days={len(retrieval)} matched_tccon_days={matched}")
    print(f"tccon_year_range={start_year}-{end_year}")
    print(f"tccon_daily_days={len(tccon_daily)} tccon_core_points={len(tccon_core)}")


if __name__ == "__main__":
    plot()

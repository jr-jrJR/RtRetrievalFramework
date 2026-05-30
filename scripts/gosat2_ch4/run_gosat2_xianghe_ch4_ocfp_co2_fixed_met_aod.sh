#!/usr/bin/env bash
set -euo pipefail

root_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
prepared_dir="${PREPARED_DIR:-/mnt/hgfs/毕设数据/gosat2_download_work/xianghe_pm1_fts2_l1b_swir/prepared_for_rtrf}"
workdir="${WORKDIR:-$prepared_dir/ch4_ocfp_co2_fixed_met_aod_retrievals}"
match_table="${MATCH_TABLE:-$prepared_dir/gosat2_xianghe_100km_match_table_idw.csv}"
source_tasks="${SOURCE_TASKS:-}"
tccon_daily_file="${TCCON_DAILY_FILE:-}"
spectrum_file="${spectrum_file:-${SPECTRUM_FILE:-$prepared_dir/gosat2_xianghe_100km_acos_l1b.h5}}"
met_file="${met_file:-${MET_FILE:-$prepared_dir/gosat2_xianghe_100km_acos_met_idw.h5}}"
l2_fp="${L2_FP:-/home/user/download/build_optimized/l2_fp}"
co2_config="${CO2_CONFIG:-$root_dir/input/gosat/config/config_co2_ocfp_seed_fixed_met_aod.lua}"
ch4_config="${CH4_CONFIG:-$root_dir/input/gosat/config/config_ch4_ocfp_from_co2.lua}"
static_input="${STATIC_INPUT:-$root_dir/input/gosat/input/l2_gosat_static_input.h5}"
GOSAT_CO2_STATIC_FILE="${GOSAT_CO2_STATIC_FILE:-$prepared_dir/l2_gosat_static_input_gosat2_co2_seed.h5}"
GOSAT_CH4_STATIC_FILE="${GOSAT_CH4_STATIC_FILE:-$prepared_dir/l2_gosat_static_input_ch4_ocfp.h5}"
ABSCO_PATH="${ABSCO_PATH:-/home/user/ABSCO}"
postprocess_py="${POSTPROCESS_PY:-$root_dir/augment_gosat_ch4_outputs_with_xch4.py}"
jobs="${JOBS:-4}"
limit="${LIMIT:-0}"

export LUA_PATH="$root_dir/input/common/config/?.lua;$root_dir/input/gosat/config/?.lua;$root_dir/input/oco/config/?.lua;$root_dir/input/fts/config/?.lua;${LUA_PATH:-}"

mkdir -p "$workdir/out_co2" "$workdir/out_ch4" "$workdir/log_co2" "$workdir/log_ch4"

python3 "$root_dir/prepare_gosat_ch4_static.py" \
  --input-static "$static_input" \
  --output-static "$GOSAT_CO2_STATIC_FILE" \
  --l1b-file "$spectrum_file" \
  --window-mode co2 \
  --overwrite

python3 "$root_dir/prepare_gosat_ch4_static.py" \
  --input-static "$static_input" \
  --output-static "$GOSAT_CH4_STATIC_FILE" \
  --l1b-file "$spectrum_file" \
  --window-mode ch4 \
  --overwrite

tmp_tasks="$workdir/gosat2_xianghe_ch4_co2_fixed_met_aod_tasks.tsv"
selected_csv="$workdir/gosat2_xianghe_ch4_co2_fixed_met_aod_selected_soundings.csv"
python3 - "$match_table" "$met_file" "$tmp_tasks" "$selected_csv" "$limit" "$tccon_daily_file" "$source_tasks" <<'PY'
import csv
import sys
from datetime import datetime

import h5py
import numpy as np

match_table, met_file, out_tsv, selected_csv, limit_s, tccon_daily_file, source_tasks = sys.argv[1:8]
limit = int(limit_s)


def parse_date(value):
    for fmt in ("%Y/%m/%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    return datetime.fromisoformat(value.replace("Z", "+00:00")).date()


def load_source_sids(path):
    if not path:
        return None
    sids = []
    with open(path, newline="", encoding="utf-8-sig") as src:
        sample = src.read(1024)
        src.seek(0)
        if "," in sample:
            reader = csv.DictReader(src)
            key = "sounding_id" if "sounding_id" in (reader.fieldnames or []) else (reader.fieldnames or [""])[0]
            for row in reader:
                sid = row.get(key, "").strip()
                if sid:
                    sids.append(sid)
        else:
            for line in src:
                sid = line.strip().split()[0] if line.strip() else ""
                if sid and sid != "sounding_id":
                    sids.append(sid)
    return sids


tccon_by_date = {}
if tccon_daily_file:
    with open(tccon_daily_file, newline="", encoding="utf-8-sig") as tccon_src:
        for row in csv.DictReader(tccon_src):
            if row.get("date_utc"):
                tccon_by_date[parse_date(row["date_utc"])] = row

source_sids = load_source_sids(source_tasks)
source_sid_set = set(source_sids) if source_sids else None

with h5py.File(met_file, "r") as h:
    surface_pressure = h["/ecmwf/surface_pressure"][:, 0, 0]
    temperature0 = h["/ecmwf/temperature"][:, 0, 0, 0]

selected_fields = [
    "prepared_row",
    "sounding_id",
    "obs_time_utc",
    "lat",
    "lon",
    "distance_km",
    "tccon_date_utc",
    "tccon_n_obs",
    "tccon_xch4_mean",
    "tccon_xch4_error_mean",
    "met_aod_total",
    "interp_method",
]

n = 0
skipped_bad_met = 0
skipped_no_tccon = 0
skipped_no_source = 0
with open(match_table, newline="", encoding="utf-8-sig") as src, \
        open(out_tsv, "w", encoding="utf-8") as dst, \
        open(selected_csv, "w", newline="", encoding="utf-8") as selected_dst:
    selected_writer = csv.DictWriter(selected_dst, fieldnames=selected_fields)
    selected_writer.writeheader()
    for idx, row in enumerate(csv.DictReader(src)):
        sid = row.get("sounding_id", "").strip()
        if not sid:
            continue
        if source_sid_set is not None and sid not in source_sid_set:
            skipped_no_source += 1
            continue
        if limit > 0 and n >= limit:
            break
        tccon_row = {}
        if tccon_by_date:
            obs_date = parse_date(row["obs_time_utc"])
            tccon_row = tccon_by_date.get(obs_date)
            if not tccon_row:
                skipped_no_tccon += 1
                continue
        if not (
            np.isfinite(surface_pressure[idx])
            and 0.0 < surface_pressure[idx] < 120000.0
            and np.isfinite(temperature0[idx])
            and temperature0[idx] > 0.0
        ):
            skipped_bad_met += 1
            continue
        aod = row.get("met_aod_total") or "0.01"
        dst.write(f"{sid}\t{aod}\n")
        selected_writer.writerow({
            "prepared_row": idx,
            "sounding_id": sid,
            "obs_time_utc": row.get("obs_time_utc", ""),
            "lat": row.get("lat", ""),
            "lon": row.get("lon", ""),
            "distance_km": row.get("distance_km", ""),
            "tccon_date_utc": tccon_row.get("date_utc", ""),
            "tccon_n_obs": tccon_row.get("n_obs", ""),
            "tccon_xch4_mean": tccon_row.get("xch4_mean", ""),
            "tccon_xch4_error_mean": tccon_row.get("xch4_error_mean", ""),
            "met_aod_total": aod,
            "interp_method": row.get("interp_method", ""),
        })
        n += 1
print(
    f"tasks={n} skipped_bad_met={skipped_bad_met} "
    f"skipped_no_tccon={skipped_no_tccon} skipped_not_in_source={skipped_no_source}"
)
PY

run_one() {
  local sid="$1"
  local fixed_aod_base="$2"
  local retrieval_sid="${sid}${GOSAT_POLARIZATION:-P}"
  local co2_out="$workdir/out_co2/retrieval_${sid}_co2.h5"
  local ch4_out="$workdir/out_ch4/retrieval_${sid}_ch4_ocfp.h5"
  local co2_log="$workdir/log_co2/retrieval_${sid}_co2.log"
  local ch4_log="$workdir/log_ch4/retrieval_${sid}_ch4_ocfp.log"

  if [[ ! -s "$co2_out" ]]; then
    (
      export sounding_id="$retrieval_sid"
      export spectrum_file="$spectrum_file"
      export met_file="$met_file"
      export ABSCO_PATH="$ABSCO_PATH"
      export GOSAT_STATIC_FILE="$GOSAT_CO2_STATIC_FILE"
      export FIXED_AOD_BASE="$fixed_aod_base"
      "$l2_fp" "$co2_config" "$co2_out"
    ) >"$co2_log" 2>&1 || {
      echo "FAIL_CO2 $sid $fixed_aod_base"
      return 1
    }
  fi

  if [[ ! -s "$ch4_out" ]]; then
    (
      export sounding_id="$retrieval_sid"
      export spectrum_file="$spectrum_file"
      export met_file="$met_file"
      export l2_retrieval_file="$co2_out"
      export GOSAT_CH4_STATIC_FILE="$GOSAT_CH4_STATIC_FILE"
      export ABSCO_PATH="$ABSCO_PATH"
      "$l2_fp" "$ch4_config" "$ch4_out"
    ) >"$ch4_log" 2>&1 || {
      echo "FAIL_CH4 $sid $fixed_aod_base"
      return 1
    }
  fi

  echo "OK $sid $fixed_aod_base"
}

export -f run_one
export workdir spectrum_file met_file l2_fp co2_config ch4_config GOSAT_CO2_STATIC_FILE GOSAT_CH4_STATIC_FILE ABSCO_PATH

parallel_cmd="/home/user/download/build_optimized/install/bin/parallel"
if [[ ! -x "$parallel_cmd" ]]; then
  parallel_cmd="parallel"
fi

"$parallel_cmd" -j "$jobs" --colsep '\t' --line-buffer run_one {1} {2} :::: "$tmp_tasks" \
  | tee "$workdir/batch_status_gosat2_xianghe_ch4_ocfp_co2_fixed_met_aod.log"

python3 "$postprocess_py" "$workdir/out_ch4" \
  | tee "$workdir/xch4_postprocess.log"

#!/usr/bin/env bash
# ==============================================================================
# OCO-3 Xianghe CO2 Standard Retrieval Runner (fixed-TCWV-ref)
# ==============================================================================
set -euo pipefail

# 1. Resolve Script and Base Directories
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "$script_dir/../.." && pwd)"

# 2. Path Portability with NFC/NFD Fallback Resolvers
default_workdir_raw="/mnt/hgfs/毕设数据/香河反演_fixedTCWV_ref"
resolved_workdir=$(python3 -c "
import os, sys, unicodedata
p = sys.argv[1]
if os.path.exists(p):
    print(p)
    sys.exit(0)
parts = p.split('/')
current = '/'
for part in parts:
    if not part: continue
    part_nfc = unicodedata.normalize('NFC', part)
    part_nfd = unicodedata.normalize('NFD', part)
    found = False
    if os.path.exists(current):
        for item in os.listdir(current):
            item_normalized = unicodedata.normalize('NFC', item)
            if item_normalized == part_nfc or item_normalized == part_nfd or item == part:
                current = os.path.join(current, item)
                found = True
                break
    if not found:
        current = os.path.join(current, part)
print(current)
" "$default_workdir_raw")

workdir="${WORKDIR:-$resolved_workdir}"
selection_csv="${SELECTION_CSV:-$workdir/xianghe_nearest_3_fixed_tcwv_ref.csv}"

# 3. Executable and Config Lookup
default_config="$repo_root/configs/oco3_co2_standard/config_oco3_co2_fixed_tcwv_ref.lua"
config="${CO2_CONFIG:-$default_config}"

default_l2_fp="/home/user/download/build_optimized/l2_fp"
if [[ ! -x "$default_l2_fp" ]]; then
  default_l2_fp="l2_fp"
fi
l2_fp="${L2_FP:-$default_l2_fp}"

jobs="${JOBS:-2}"
limit="${LIMIT:-0}"

# Create Output/Log directories in workdir
mkdir -p "$workdir/out" "$workdir/log"

# Define the runner function for GNU Parallel
run_one() {
  local sid="$1"
  local granule="$2"
  local rank="$3"
  local spectrum_file="$4"
  local met_file="$5"
  local fixed_aod_base="$6"
  
  local out="$workdir/out/retrieval_${sid}_oco3_xianghe_g${granule}_r${rank}.h5"
  local err="$out.error"
  local log="$workdir/log/retrieval_${sid}_oco3_xianghe_g${granule}_r${rank}.log"
  
  if [[ -s "$out" ]]; then
    echo "SKIP $sid $granule $rank $fixed_aod_base"
    return 0
  fi
  rm -f "$err"
  
  (
    export sounding_id="$sid"
    export spectrum_file="$spectrum_file"
    export met_file="$met_file"
    export FIXED_AOD_BASE="$fixed_aod_base"
    export FIXED_TCWV_SCALE="1.00"
    "$l2_fp" "$config" "$out"
  ) >"$log" 2>&1 && echo "OK $sid $granule $rank $fixed_aod_base" || {
    rm -f "$out"
    : > "$err"
    echo "FAIL $sid $granule $rank $fixed_aod_base"
    return 1
  }
}

export -f run_one
export workdir config l2_fp

# Create Temporary Task List (with optional LIMIT clipping)
tmp_tasks="$workdir/xianghe_fixed_tcwv_ref_tasks.tsv"
python3 - "$selection_csv" "$tmp_tasks" "$limit" <<'PY'
import csv
import sys
import os

selection_csv, out_tsv, limit_val = sys.argv[1], sys.argv[2], int(sys.argv[3])

with open(selection_csv, newline="") as f, open(out_tsv, "w", newline="") as o:
    reader = csv.DictReader(f)
    count = 0
    for row in reader:
        if limit_val > 0 and count >= limit_val:
            break
        o.write(
            "\t".join(
                [
                    row["sounding_id"],
                    row["granule"],
                    row["rank"],
                    row["l1b_file"],
                    row["met_file"],
                    row.get("aod_total", "0.01"),
                ]
            )
            + "\n"
        )
        count += 1
PY

# GNU Parallel Lookup
parallel_cmd="/home/user/download/build_optimized/install/bin/parallel"
if [[ ! -x "$parallel_cmd" ]]; then
  parallel_cmd="parallel"
fi

# Run tasks in parallel
"$parallel_cmd" -j "$jobs" --colsep '\t' --line-buffer run_one {1} {2} {3} {4} {5} {6} :::: "$tmp_tasks" \
  | tee "$workdir/batch_status_oco3_xianghe_fixed_tcwv_ref.log"

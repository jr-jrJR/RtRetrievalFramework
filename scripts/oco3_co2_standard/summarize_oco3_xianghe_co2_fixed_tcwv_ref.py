#!/usr/bin/env python3
# ==============================================================================
# OCO-3 Xianghe CO2 Retrieval Summary compiler (fixed-TCWV-ref)
# ==============================================================================
import csv
import math
import os
import sys
import unicodedata
from pathlib import Path

try:
    import h5py
except ImportError:
    h5py = None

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

def as_float(value, default=math.nan):
    try:
        return float(value)
    except Exception:
        return default

def read_scalar(h5, candidates):
    for path in candidates:
        if path in h5:
            try:
                import numpy as np
                return float(np.asarray(h5[path]).reshape(-1)[0]), path
            except Exception:
                pass
    return math.nan, ""

def main():
    # 1. Resolve workspace and selection paths
    default_workdir = "/mnt/hgfs/毕设数据/香河反演_fixedTCWV_ref"
    workdir_raw = os.environ.get("WORKDIR", default_workdir)
    workdir = get_nfd_safe_path(workdir_raw)
    
    selection_raw = os.environ.get("SELECTION_CSV", str(workdir / "xianghe_nearest_3_fixed_tcwv_ref.csv"))
    selection_csv = get_nfd_safe_path(selection_raw)
    
    summary_csv = workdir / "xianghe_nearest_3_fixed_tcwv_ref_retrieval_summary.csv"
    
    print(f"Workspace resolved: {workdir}")
    print(f"Selection CSV resolved: {selection_csv}")
    print(f"Summary CSV destination: {summary_csv}")
    
    if not selection_csv.exists():
        print(f"ERROR: Selection CSV does not exist: {selection_csv}", file=sys.stderr)
        sys.exit(1)
        
    out_dir = workdir / "out"
    log_dir = workdir / "log"
    
    # 2. Load Selection Metadata
    soundings = []
    with selection_csv.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for r in reader:
            soundings.append(r)
            
    print(f"Loaded {len(soundings)} soundings from selection metadata.")
    
    if h5py is None:
        print("WARNING: h5py package is not installed. Will skip HDF5 parsing, reporting basic file statuses only.", file=sys.stderr)
        
    summary_rows = []
    status_counts = {"hdf_output": 0, "hard_fail_error_file": 0, "not_started_or_missing": 0}
    quality_counts = {"good": 0, "bad": 0}
    
    # 3. Scan and compile metadata
    for s in soundings:
        sid = s["sounding_id"]
        granule = s.get("granule", "")
        rank = s.get("rank", "")
        
        h5_name = f"retrieval_{sid}_oco3_xianghe_g{granule}_r{rank}.h5"
        h5_path = out_dir / h5_name
        err_path = out_dir / (h5_name + ".error")
        log_path = log_dir / f"retrieval_{sid}_oco3_xianghe_g{granule}_r{rank}.log"
        
        row = {
            "sounding_id": sid,
            "granule": granule,
            "rank": rank,
            "obs_time_utc": s.get("obs_time_utc", ""),
            "lat": s.get("lat", ""),
            "lon": s.get("lon", ""),
            "distance_km": s.get("distance_km", ""),
            "aod_total": s.get("aod_total", ""),
            "status": "not_started_or_missing",
            "xco2_ppm": "",
            "xco2_uncert_ppm": "",
            "co2_scale_factor": "",
            "h2o_scale_factor": "",
            "outcome_flag": "",
            "iterations": "",
            "quality": ""
        }
        
        if h5_path.exists():
            row["status"] = "hdf_output"
            status_counts["hdf_output"] += 1
            
            # Read from HDF5
            if h5py is not None:
                try:
                    with h5py.File(h5_path, "r") as h:
                        # Outcome
                        outcome, _ = read_scalar(h, ["/RetrievalResults/outcome_flag"])
                        row["outcome_flag"] = int(outcome) if math.isfinite(outcome) else ""
                        
                        # Iterations
                        iters, _ = read_scalar(h, ["/RetrievalResults/iterations"])
                        row["iterations"] = int(iters) if math.isfinite(iters) else ""
                        
                        # XCO2
                        xco2, _ = read_scalar(h, ["/RetrievalResults/xco2", "/RetrievalResults/xco2_dry", "/RetrievalResults/co2_column_average"])
                        if math.isfinite(xco2):
                            row["xco2_ppm"] = xco2 * 1e6 if xco2 < 0.01 else xco2
                            
                        # XCO2 Uncertainty
                        xco2_unc, _ = read_scalar(h, ["/RetrievalResults/xco2_uncert", "/RetrievalResults/xco2_uncertainty", "/RetrievalResults/xco2_error"])
                        if math.isfinite(xco2_unc):
                            row["xco2_uncert_ppm"] = xco2_unc * 1e6 if xco2_unc < 0.01 else xco2_unc
                            
                        # CO2 Scale Factor
                        co2_sf, _ = read_scalar(h, ["/RetrievalResults/co2_scale_factor"])
                        row["co2_scale_factor"] = co2_sf if math.isfinite(co2_sf) else ""
                        
                        # H2O Scale Factor
                        h2o_sf, _ = read_scalar(h, ["/RetrievalResults/h2o_scale_factor"])
                        row["h2o_scale_factor"] = h2o_sf if math.isfinite(h2o_sf) else ""
                        
                except Exception as e:
                    print(f"Error reading file {h5_path}: {e}", file=sys.stderr)
            
            # Classification
            if row["outcome_flag"] == 1:
                row["quality"] = "good"
                quality_counts["good"] += 1
            else:
                row["quality"] = "bad"
                quality_counts["bad"] += 1
                
        elif err_path.exists():
            row["status"] = "hard_fail_error_file"
            status_counts["hard_fail_error_file"] += 1
        else:
            row["status"] = "not_started_or_missing"
            status_counts["not_started_or_missing"] += 1
            
        summary_rows.append(row)
        
    # 4. Write Summary CSV
    fields = [
        "sounding_id", "granule", "rank", "obs_time_utc", "lat", "lon", 
        "distance_km", "aod_total", "status", "xco2_ppm", "xco2_uncert_ppm", 
        "co2_scale_factor", "h2o_scale_factor", "outcome_flag", "iterations", "quality"
    ]
    with summary_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for r in summary_rows:
            writer.writerow(r)
            
    print(f"Compilation Complete! Summary CSV written to: {summary_csv}")
    print("--------------------------------------------------")
    print(f"Processing statuses:")
    for k, v in status_counts.items():
        print(f"  - {k}: {v}")
    print(f"Classified Qualities:")
    for k, v in quality_counts.items():
        print(f"  - {k}: {v}")
    print("--------------------------------------------------")

if __name__ == "__main__":
    main()

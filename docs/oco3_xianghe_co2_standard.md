# OCO-3 Xianghe CO2 Standard Retrieval Workflow (fixed-TCWV-ref)

This document details the configuration, implementation, operational runner, and TCCON comparison scripts for the standardized OCO-3 dry-air column-averaged mole fraction of carbon dioxide ($\text{XCO}_2$) retrieval workflow over Xianghe, China. This baseline setup is known as the `fixed-TCWV-ref` workflow.

---

## 1. Workflow Background & Purpose

The OCO-3 standard retrieval serves as a reference full-physics Carbon Dioxide ($\text{CO}_2$) retrieval baseline. In multi-satellite Greenhouse Gas (GHG) monitoring, establishing a high-quality, standardized $\text{CO}_2$ retrieval framework is essential because:
1. **Physical Validation**: Comparing OCO-3 retrievals against regional TCCON observations validates the fundamental radiative transfer (RT) models, spectral line databases (ABSCO), and instrument parameters (such as dispersion and ILS).
2. **Methodological Baseline**: The `fixed-TCWV-ref` (fixed Total Column Water Vapor reference) method locks meteorological water vapor profiles during iteration to prevent the optimization algorithm from degenerating and compensating spectral residuals through spurious H2O variations. This ensures that the retrieved scaling factor directly reflects the true $\text{CO}_2$ dry columns.

---

## 2. Comparison: OCO-3 Standard vs. GOSAT-2 CH4 CO2 Seed Configurations

Although both workflows use optimal estimation, they vary significantly due to instrument and methodological configurations:

| Parameter | OCO-3 Standard Retrieval (`fixed-TCWV-ref`) | GOSAT-2 CH4 Seed Retrieval (`fixed-met-aod`) |
| :--- | :--- | :--- |
| **Bands / Spectrometers** | `WCO2 SCO2` (2 bands) | `O2-A`, `WCO2`, `SCO2` (3 bands) |
| **O2 Absorption Band** | **Excluded**. (No O2-A band is simulated or fitted). | **Included**. (O2-A band is vital to retrieve surface pressure). |
| **H2O Retrieval** | **Fixed / Disabled**. `H2O.retrieved = false`. | **Retrieved**. H2O scaling factor is actively optimized. |
| **Aerosol Properties** | Fixed stratospheric $\text{AOD}$ (`ST_FIXED`, locked to `base_aod = 0.0388`, retrieval disabled). | Fixed stratospheric $\text{AOD}$ (`ST_FIXED`, locked to `base_aod = 0.01`, retrieval disabled). |
| **Ground Simulation** | Uses OCO-3 customized land characteristics. | Locked to Lambertian reflection across all bands (`AlwaysLambertian`). |
| **Instrument Dispersion** | Uses OCO-3 baseline dispersion polynomials. | Custom Dispersion retrieved per-band. |
| **Max Iterations** | `5` iterations. | `5` iterations (default `7` in base configs). |

---

## 3. Directory Layout & File Manifest

The OCO-3 standard CO2 retrieval is isolated under the following structure in the repository:

```text
configs/oco3_co2_standard/
└── config_oco3_co2_fixed_tcwv_ref.lua    # LUA configuration defining the standard WCO2/SCO2 setup

scripts/oco3_co2_standard/
├── run_oco3_xianghe_co2_fixed_tcwv_ref.sh       # Batch parallel runner (using GNU Parallel)
├── summarize_oco3_xianghe_co2_fixed_tcwv_ref.py # Parses outcome, XCO2, and compiles summary CSV
└── plot_oco3_xianghe_co2_fixed_tcwv_ref_tccon.py # TCCON match-up plotting and statistics compiler

examples/oco3_co2_standard/
├── xianghe_nearest_3_fixed_tcwv_ref.csv        # Example sounding selection CSV
├── xianghe_fixed_tcwv_ref_tccon_daily_match_clean_mean_dist_lt100km.csv  # Daily average TCCON matches
└── xianghe_fixed_tcwv_ref_tccon_xco2_compare_clean_mean_400_435_dist_lt100km.png # Timeseries compare plot

docs/
└── oco3_xianghe_co2_standard.md                 # This delivery documentation
```

---

## 4. Run & Reproducibility Guide

To execute the pipeline, configure the environment variables and run:

```bash
# 1. Configure standard paths and variables
export ABSCO_PATH="/path/to/absco_tables"
export WORKDIR="/path/to/your/workdir"      # Defaults to /mnt/hgfs/毕设数据/香河反演_fixedTCWV_ref
export SELECTION_CSV="$WORKDIR/xianghe_nearest_3_fixed_tcwv_ref.csv"
export JOBS=4                               # Number of parallel tasks
export LIMIT=0                              # 0 processes all soundings; > 0 limits the run (smoke test)

# 2. Run the batch parallel execution
bash scripts/oco3_co2_standard/run_oco3_xianghe_co2_fixed_tcwv_ref.sh

# 3. Summarize results
python3 scripts/oco3_co2_standard/summarize_oco3_xianghe_co2_fixed_tcwv_ref.py

# 4. Compare with TCCON XCO2
export TCCON_DIR="/path/to/TCCON_Xianghe整理" # Path to TCCON observations
python3 scripts/oco3_co2_standard/plot_oco3_xianghe_co2_fixed_tcwv_ref_tccon.py
```

---

## 5. Output Files & Verification

### 5.1 Compilation Status
Successful executions of `run_one` will create:
* **HDF5 Outputs**: `out/retrieval_${sounding_id}_oco3_xianghe_g${granule}_r${rank}.h5` containing the complete retrieved state vector and statistics.
* **Logs**: `log/retrieval_${sounding_id}_oco3_xianghe_g${granule}_r${rank}.log` recording complete solver execution stdout/stderr.
* **Errors**: If a sounding fails, `out/retrieval_*.error` is created to flag the hard failure.

### 5.2 Retrieval Summarization
The `summarize_oco3_*.py` script reads from the successful HDF5 outputs and compiles a summary database `xianghe_nearest_3_fixed_tcwv_ref_retrieval_summary.csv` inside your `WORKDIR`. It classifies soundings into status categories (`hdf_output`, `hard_fail_error_file`, `not_started_or_missing`) and classifies outcome flags (`good` for successful outcome flag == 1, `bad` otherwise).

### 5.3 Ground Truth Comparison (TCCON)
The TCCON comparison script matches OCO-3 overpass averages with concurrent ground-based FTS daily means at Xianghe. It generates:
* `xianghe_fixed_tcwv_ref_tccon_daily_match_clean_mean_dist_lt100km.csv`: The matched days table with calculated differences.
* `xianghe_fixed_tcwv_ref_tccon_xco2_compare_clean_mean_400_435_dist_lt100km.png`: A double-panel plot demonstrating timeseries values (top) and daily biases (bottom).

---

## 6. Large Data Policy

To keep the repository lightweight and clean for standard Git versioning, **large physical files are excluded** from commits via `.gitignore`:
* **Excluded**:
  * Raw HDF5 outputs (`out/*.h5`) and error logs (`out/*.error`).
  * Run standard log files (`log/*.log`).
  * Large OCO-3 L1B spectral files (`.nc`) or meteorological inputs (`.met`).
* **Included**:
  * Complete source code, LUA configs, bash parallel scripts, and python post-processors.
  * Selection metadata (`.csv`) and aggregated matchup summary tables.
  * Time series png and svg plots.

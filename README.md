# RT Retrieval Framework - Greenhouse Gas Retrieval Delivery Package

Welcome to the unified GHG retrieval delivery package for the GOSAT-2 Methane ($\text{XCH}_4$) and OCO-3 Carbon Dioxide ($\text{XCO}_2$) retrieval workflows over Xianghe, China.

This delivery package is fully contained within the **`gosat2-xianghe-ch4_and_co2-delivery`** branch. It organizes configurations, parallel operational runners, post-processing utilities, ground-truth TCCON comparison scripts, and evaluation outcomes.

---

## 1. Delivery Workflows

### 🟢 GOSAT-2 Xianghe CH4 Retrieval Workflow
A robust two-stage proxy-seeded methane retrieval workflow:
1. **Stage 1 (CO2 Seed Retrieval)**: Retrieves surface pressure, temperature offsets, albedos, and water vapor under fixed stratospheric Met AOD.
2. **Stage 2 (CH4 Proxy-Seeded Retrieval)**: Seeds the active state vector using Stage 1 retrieved outputs for an ultra-stable, high-accuracy Rayleigh-only $\text{XCH}_4$ retrieval.

* **Documentation**: [docs/gosat2_ch4_delivery.md](docs/gosat2_ch4_delivery.md)
* **Configs**: `configs/gosat2_ch4/`
* **Scripts**: `scripts/gosat2_ch4/`
* **Examples**: `examples/gosat2_ch4/`

### 🔵 OCO-3 Xianghe CO2 Standard Retrieval Workflow
A standardized OCO-3 baseline CO2 retrieval workflow utilizing the `fixed-TCWV-ref` method:
1. **Config**: Employs the `WCO2 SCO2` spectrometers, retrieves $\text{CO}_2$ dry columns while locking meteorological water vapor and stratospheric AOD.
2. **Standardization**: Serves as a fundamental calibration baseline and method validation reference.

* **Documentation**: [docs/oco3_xianghe_co2_standard.md](docs/oco3_xianghe_co2_standard.md)
* **Configs**: `configs/oco3_co2_standard/`
* **Scripts**: `scripts/oco3_co2_standard/`
* **Examples**: `examples/oco3_co2_standard/`

---

## 2. Quick Operations Guide

### 2.1 Running GOSAT-2 CH4 Retrieval Pipeline
```bash
# Set environment paths and execute
export static_file="/path/to/l2_gosat_static_input.h5"
export ABSCO_PATH="/path/to/absco_tables"

# Run batch execution
bash scripts/gosat2_ch4/run_gosat2_xianghe_ch4_ocfp_co2_fixed_met_aod.sh

# Compile comparison statistics and plot daily time series
export WORKDIR="/tmp/gosat2_ch4_nearest3_by_date_co2_fixed_met_aod_idw_iter5_run57"
export TCCON_DAILY_CSV="/path/to/TCCON_Xianghe_daily_mean.csv"
python3 scripts/gosat2_ch4/plot_gosat2_ch4_vs_tccon_nearest3_by_date.py
```

### 2.2 Running OCO-3 CO2 Standard Retrieval Pipeline
```bash
# Set environment paths and execute
export ABSCO_PATH="/path/to/absco_tables"
export WORKDIR="/path/to/your/oco3_workdir"
export SELECTION_CSV="$WORKDIR/xianghe_nearest_3_fixed_tcwv_ref.csv"

# Run parallel batch execution
JOBS=4 LIMIT=0 bash scripts/oco3_co2_standard/run_oco3_xianghe_co2_fixed_tcwv_ref.sh

# Summarize results
python3 scripts/oco3_co2_standard/summarize_oco3_xianghe_co2_fixed_tcwv_ref.py

# Plot OCO-3 vs TCCON comparison
export TCCON_DIR="/path/to/TCCON_Xianghe整理"
python3 scripts/oco3_co2_standard/plot_oco3_xianghe_co2_fixed_tcwv_ref_tccon.py
```

---

## 3. Large Data Exclusions (.gitignore)

To ensure repository lightweightness, large physical datasets are strictly excluded from commits:
* **Excluded**:
  * Raw HDF5 outputs (`out/*.h5`) and error logs (`out/*.error`).
  * Run standard log files (`log/*.log`).
  * Large satellite Level 1B (`.nc`/`.h5`) spectra or `.met` meteorology.
* **Committed**:
  * Complete source code, LUA configurations, parallel runners, and python post-processors.
  * Selection metadata (`.csv`) and aggregated matchup summary tables.
  * Processed daily time series plots (`.png` and `.svg`).

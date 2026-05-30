from __future__ import annotations
import csv
import math
from collections import defaultdict
from datetime import datetime, date
from pathlib import Path

import h5py
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

import os
import unicodedata

def get_nfd_safe_path(path_str: str) -> Path:
    # Try the path as is (usually NFC)
    path = Path(path_str)
    if path.exists():
        return path
    
    # If not exists, try NFD decomposition
    nfd_str = unicodedata.normalize('NFD', path_str)
    nfd_path = Path(nfd_str)
    if nfd_path.exists():
        return nfd_path
        
    # If still not found, try walking components to resolve NFD/NFC mismatch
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

work = Path(os.environ.get('WORKDIR', '/tmp/gosat2_ch4_nearest3_by_date_co2_fixed_met_aod_idw_iter5_run57'))
out_dir = work / 'plots_tccon_timeseries'
out_dir.mkdir(parents=True, exist_ok=True)
selection_csv = work / 'gosat2_xianghe_nearest3_by_date_selection.csv'

tccon_daily_raw = os.environ.get('TCCON_DAILY_CSV', '/mnt/hgfs/毕设数据/TCCON_Xianghe整理/TCCON_Xianghe_daily_mean_20180614_20241231.csv')
tccon_daily_csv = get_nfd_safe_path(tccon_daily_raw)

ch4_dir = work / 'out_ch4'
match_csv = work / 'gosat2_xianghe_nearest3_by_date_tccon_match.csv'
daily_csv = work / 'gosat2_xianghe_nearest3_by_date_daily_tccon_match.csv'
plot_png = out_dir / 'xch4_daily_timeseries_vs_tccon.png'
plot_svg = out_dir / 'xch4_daily_timeseries_vs_tccon.svg'



def parse_date(value: str) -> date:
    value = value.strip().replace('/', '-')
    parts = value.split('-')
    if len(parts) != 3:
        raise ValueError(value)
    return date(int(parts[0]), int(parts[1]), int(parts[2]))


def fnum(v):
    if v is None:
        return math.nan
    s = str(v).strip()
    if not s:
        return math.nan
    try:
        return float(s)
    except ValueError:
        return math.nan

# Load selection rows: these are the intended 57 nearest-3 points.
with selection_csv.open(newline='', encoding='utf-8-sig') as f:
    selection_rows = list(csv.DictReader(f))
selection_by_sid = {r['sounding_id']: r for r in selection_rows}
selected_dates = sorted({datetime.fromisoformat(r['obs_time_utc'].replace('Z', '+00:00')).date() for r in selection_rows})

# Load TCCON daily CH4.
tccon_by_date = {}
with tccon_daily_csv.open(newline='', encoding='utf-8-sig') as f:
    for r in csv.DictReader(f):
        d = parse_date(r['date_utc'])
        x = fnum(r.get('xch4_mean'))
        if math.isfinite(x):
            tccon_by_date[d] = {
                'tccon_date_utc': d,
                'tccon_n_obs': int(float(r.get('n_obs') or 0)),
                'tccon_xch4_mean': x,
                'tccon_xch4_error_mean': fnum(r.get('xch4_error_mean')),
                'tccon_xch4_std': fnum(r.get('xch4_std')),
            }

# Read successful CH4 retrievals.
retrieval_rows = []
for path in sorted(ch4_dir.glob('retrieval_*_ch4_ocfp.h5')):
    sid = path.name.removeprefix('retrieval_').removesuffix('_ch4_ocfp.h5')
    sel = selection_by_sid.get(sid, {})
    with h5py.File(path, 'r') as h:
        rr = h['/RetrievalResults']
        xch4 = float(rr['xch4'][0]) * 1e6
        xch4_ap = float(rr['xch4_apriori'][0]) * 1e6 if 'xch4_apriori' in rr else math.nan
        xch4_unc = float(rr['xch4_uncert'][0]) * 1e6 if 'xch4_uncert' in rr else math.nan
        xco2 = float(rr['xco2'][0]) if 'xco2' in rr else math.nan
        iters = int(rr['iterations'][0]) if 'iterations' in rr else -1
        outcome = int(rr['outcome_flag'][0]) if 'outcome_flag' in rr else -1
    obs_time = sel.get('obs_time_utc') or f'{sid[:4]}-{sid[4:6]}-{sid[6:8]}T{sid[8:10]}:{sid[10:12]}:{sid[12:14]}Z'
    obs_date = datetime.fromisoformat(obs_time.replace('Z', '+00:00')).date()
    t = tccon_by_date.get(obs_date)
    row = {
        'sounding_id': sid,
        'obs_time_utc': obs_time,
        'date_utc': obs_date.isoformat(),
        'lat': sel.get('lat', ''),
        'lon': sel.get('lon', ''),
        'distance_km': sel.get('distance_km', ''),
        'retrieval_xch4_ppm': xch4,
        'retrieval_xch4_apriori_ppm': xch4_ap,
        'retrieval_xch4_uncert_ppb': xch4_unc * 1000.0,
        'retrieval_xco2_ppm': xco2,
        'ch4_iterations': iters,
        'ch4_outcome_flag': outcome,
        'output_file': str(path),
        'has_tccon': t is not None,
        'tccon_n_obs': t['tccon_n_obs'] if t else '',
        'tccon_xch4_mean': t['tccon_xch4_mean'] if t else '',
        'tccon_xch4_error_mean': t['tccon_xch4_error_mean'] if t else '',
        'retrieval_minus_tccon_ppb': (xch4 - t['tccon_xch4_mean']) * 1000.0 if t else '',
    }
    retrieval_rows.append(row)

fields = [
    'sounding_id','obs_time_utc','date_utc','lat','lon','distance_km',
    'retrieval_xch4_ppm','retrieval_xch4_apriori_ppm','retrieval_xch4_uncert_ppb','retrieval_xco2_ppm',
    'ch4_iterations','ch4_outcome_flag','output_file','has_tccon','tccon_n_obs',
    'tccon_xch4_mean','tccon_xch4_error_mean','retrieval_minus_tccon_ppb',
]
with match_csv.open('w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    for r in retrieval_rows:
        w.writerow(r)

# Aggregate by date.
by_date = defaultdict(list)
for r in retrieval_rows:
    by_date[parse_date(r['date_utc'])].append(r)

daily_rows = []
for d in sorted(set(selected_dates) | set(by_date.keys())):
    rows = by_date.get(d, [])
    vals = np.array([float(r['retrieval_xch4_ppm']) for r in rows], dtype=float) if rows else np.array([], dtype=float)
    dist = np.array([fnum(r['distance_km']) for r in rows], dtype=float) if rows else np.array([], dtype=float)
    t = tccon_by_date.get(d)
    mean = float(np.nanmean(vals)) if vals.size else math.nan
    std = float(np.nanstd(vals, ddof=1)) if vals.size > 1 else math.nan
    sem = float(std / math.sqrt(vals.size)) if vals.size > 1 else math.nan
    daily_rows.append({
        'date_utc': d.isoformat(),
        'selected_count': sum(1 for r in selection_rows if datetime.fromisoformat(r['obs_time_utc'].replace('Z', '+00:00')).date() == d),
        'retrieval_count': int(vals.size),
        'retrieval_xch4_mean': mean if math.isfinite(mean) else '',
        'retrieval_xch4_std': std if math.isfinite(std) else '',
        'retrieval_xch4_sem': sem if math.isfinite(sem) else '',
        'mean_distance_km': float(np.nanmean(dist)) if dist.size else '',
        'has_tccon': t is not None,
        'tccon_n_obs': t['tccon_n_obs'] if t else '',
        'tccon_xch4_mean': t['tccon_xch4_mean'] if t else '',
        'tccon_xch4_error_mean': t['tccon_xch4_error_mean'] if t else '',
        'retrieval_minus_tccon_ppb': (mean - t['tccon_xch4_mean']) * 1000.0 if (t and math.isfinite(mean)) else '',
    })

daily_fields = [
    'date_utc','selected_count','retrieval_count','retrieval_xch4_mean','retrieval_xch4_std','retrieval_xch4_sem',
    'mean_distance_km','has_tccon','tccon_n_obs','tccon_xch4_mean','tccon_xch4_error_mean','retrieval_minus_tccon_ppb'
]
with daily_csv.open('w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=daily_fields)
    w.writeheader()
    for r in daily_rows:
        w.writerow(r)

matched_selected_dates = [d for d in selected_dates if d in tccon_by_date]
matched_retrieval_dates = [parse_date(r['date_utc']) for r in daily_rows if r['has_tccon'] and r['retrieval_count']]
valid_daily = [r for r in daily_rows if r['has_tccon'] and r['retrieval_count']]
diffs = np.array([float(r['retrieval_minus_tccon_ppb']) for r in valid_daily], dtype=float)

# Plot daily time series against TCCON.
plot_dates = [parse_date(r['date_utc']) for r in daily_rows]
ret_mean = np.array([fnum(r['retrieval_xch4_mean']) for r in daily_rows], dtype=float)
ret_sem = np.array([fnum(r['retrieval_xch4_sem']) for r in daily_rows], dtype=float)
tccon_mean = np.array([fnum(r['tccon_xch4_mean']) for r in daily_rows], dtype=float)
tccon_err = np.array([fnum(r['tccon_xch4_error_mean']) for r in daily_rows], dtype=float)
retrieval_count = np.array([int(r['retrieval_count']) for r in daily_rows], dtype=int)

plt.style.use('seaborn-v0_8-whitegrid')
fig, (ax, ax2) = plt.subplots(2, 1, figsize=(13, 7.5), sharex=True, constrained_layout=True, gridspec_kw={'height_ratios': [2.2, 1.0]})

mask_tc = np.isfinite(tccon_mean)
mask_ret = np.isfinite(ret_mean)
ax.errorbar(np.array(plot_dates)[mask_tc], tccon_mean[mask_tc], yerr=tccon_err[mask_tc], fmt='o-', color='#222222', lw=1.7, ms=5, capsize=3, label='TCCON daily mean')
ret_err = np.where(np.isfinite(ret_sem), ret_sem, 0.0)
ax.errorbar(np.array(plot_dates)[mask_ret], ret_mean[mask_ret], yerr=ret_err[mask_ret], fmt='s-', color='#e07a1f', lw=1.8, ms=5, capsize=3, label='GOSAT-2 retrieval daily mean')

# Add light point scatter for individual retrievals.
for r in retrieval_rows:
    d = parse_date(r['date_utc'])
    ax.scatter(d, float(r['retrieval_xch4_ppm']), s=18, color='#e07a1f', alpha=0.35, linewidths=0)

ax.set_ylabel('XCH4 (ppm)')
ax.set_title('GOSAT-2 nearest-3 CH4 retrievals vs Xianghe TCCON daily XCH4')
ax.legend(frameon=False, loc='best')

bias_dates = [parse_date(r['date_utc']) for r in valid_daily]
bias = np.array([float(r['retrieval_minus_tccon_ppb']) for r in valid_daily], dtype=float)
colors = ['#2ca02c' if v >= 0 else '#c43c39' for v in bias]
ax2.bar(bias_dates, bias, width=7, color=colors, alpha=0.85)
ax2.axhline(0, color='0.25', lw=1.0)
ax2.set_ylabel('Retrieval - TCCON\
(ppb)')
ax2.set_xlabel('Date (UTC)')

for d, n in zip(plot_dates, retrieval_count):
    if n:
        ax.annotate(str(n), (d, ret_mean[plot_dates.index(d)]), xytext=(0, 8), textcoords='offset points', ha='center', fontsize=8, color='#a45110')

ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))
ax2.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
ax2.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))
for label in ax2.get_xticklabels():
    label.set_rotation(35)
    label.set_ha('right')

fig.savefig(plot_png, dpi=220)
fig.savefig(plot_svg)
plt.close(fig)

print('selected_dates', len(selected_dates))
print('selected_dates_with_tccon', len(matched_selected_dates))
print('retrieval_dates', len(by_date))
print('retrieval_dates_with_tccon', len(set(matched_retrieval_dates)))
print('selected_soundings', len(selection_rows))
print('successful_ch4_soundings', len(retrieval_rows))
print('matched_successful_soundings', sum(1 for r in retrieval_rows if r['has_tccon']))
print('mean_daily_bias_ppb', float(np.nanmean(diffs)) if diffs.size else 'nan')
print('median_daily_bias_ppb', float(np.nanmedian(diffs)) if diffs.size else 'nan')
print('rmse_daily_ppb', float(np.sqrt(np.nanmean(diffs**2))) if diffs.size else 'nan')
print('match_csv', match_csv)
print('daily_csv', daily_csv)
print('plot_png', plot_png)
print('plot_svg', plot_svg)
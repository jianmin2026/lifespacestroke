# Independent Verification & Monte Carlo Simulation Suite

This directory contains the deterministic Python and R scripts used to verify `lifespacestroke` numerically and methodologically (synthetic data only; zero real patient data).

## Reproduction Commands (from repository root)

```bash
# 1. Cross-engine Python vs. independent R verification (requires Rscript >= 4.0)
PYTHONPATH=src python3 verification/01_cross_engine_python_vs_r.py

# 2. 100-replicate Monte Carlo leakage/recalibration simulations + scalability & PII benchmarks
PYTHONPATH=src python3 verification/02_monte_carlo_leakage_and_scalability.py

# 3. Generate the 4-panel simulation & scalability publication figure (300 DPI)
PYTHONPATH=src python3 verification/03_plot_bmc_figure3.py
```

## Included Reference Outputs

- `cross_engine_table.csv`: All 57 Python-vs-R numerical equivalence checks (`35/35` scale/QC checks with `max |diff| = 0.0`; `22/22` statistical/recalibration checks with `max |diff| = 1.94 × 10⁻⁸`).
- `summary.csv`: Mean, SD, median, and IQR across `R = 100` Monte Carlo replicates for Sub-studies A–C.
- `paired_wilcoxon.csv`: Two-sided paired Wilcoxon signed-rank statistics and *p*-values across all comparisons.

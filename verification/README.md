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

# 4. Check tables and report full-precision results with Figure 4 and pytest
PYTHONPATH=src pytest -W error -v > /tmp/lifespacestroke-pytest.log
python3 examples/reproduce_figures.py --out-dir /tmp/lifespacestroke_v102_figs
python3 verification/04_check_results.py /tmp/lifespacestroke_v102_figs /tmp/lifespacestroke-pytest.log
```

## Included Reference Outputs

- `cross_engine_table.csv`: All 57 Python-vs-R numerical equivalence checks (`35/35` scale/QC checks with `max |diff| = 0.0`; `22/22` statistical/recalibration checks with `max |diff| = 1.5614 × 10⁻⁸`).
- `summary.csv`: Mean, SD, Monte Carlo SE, median, and IQR across `R = 100` Monte Carlo replicates for Sub-studies A–C.
- `paired_wilcoxon.csv`: First minus second differences, Monte Carlo SEs and unadjusted two-sided Wilcoxon signed-rank *p*-values. Improvement counts compare the second method with the first. Higher AUC, smaller absolute gaps, slopes and E/O closer to one, and lower losses count as improvements. Residual ICC is descriptive.
- `simulation_and_scalability_results.json` records the seed, environment, replicate data and zero-based indices of same-outcome swaps needed to separate duplicate rows. The intercept-only slope uses the transport slope after checking for a constant logit shift.

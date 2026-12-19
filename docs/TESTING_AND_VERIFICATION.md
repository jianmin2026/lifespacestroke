# Testing & Independent Verification (`lifespacestroke` v1.0.1)

`lifespacestroke` ships with **100 automated tests** executed with `-W error` (warnings treated as errors) across a four-job GitHub Actions CI matrix (`.github/workflows/ci.yml`: Python 3.10, 3.11, and 3.12 with current `scikit-learn`, plus Python 3.12 with minimum `scikit-learn==1.3.2` and Node.js 20 for frontend PWA logic verification), alongside an independent Python-vs-R and Monte Carlo verification suite in `verification/`.

---

## 1. Automated Unit, Security, Cryptography, CLI, and PWA Tests (100 Tests)

Run all 100 tests locally with zero warnings allowed:

```bash
python3 -W error -m unittest discover -s tests -v
```

| Test Module | Coverage Scope |
| :--- | :--- |
| `tests/test_lifespacestroke.py` | Deterministic scoring and edge boundaries across all seven scales (LSA-C `<=60` vs. `<60`, exact `LSA=60`, M/E/I sub-indices, longitudinal MCID `-5` and `-10` alerts, BI, TUG `>=15 s`, education-stratified MMSE, reverse-scored GDS-15, indoor/outdoor MFES, three-subscale SSRS), row-level batch QC masking, Webber heuristic `None` handling, and patient-grouped train/test splits. |
| `tests/test_backend_security_and_analytics.py` | Pseudonymous study ID enforcement, recursive direct-identifier screening (`validate_no_pii`), AES-256-GCM field encryption and same-day AAD tamper detection, PBKDF2-HMAC-SHA256 authentication, three-role RBAC and 15-minute idle timeout, SHA-256 audit-chain tamper detection, `--demo` isolation, nested 5×3 CV, Steyerberg recalibration (apparent vs. held-out), and non-causal scenario calculations. |
| `tests/test_cli_and_pwa.py` | End-to-end tests of all 9 CLI subcommands, authenticated loopback HTTP API routes, non-loopback rejection guard, and real Node.js execution of the 7-language PWA navigation, patient-context switching guards, and DOM-clearing lock screen. |

---

## 2. Independent Python vs. R Cross-Engine Verification (`57/57 PASS`)

Executed via `verification/01_cross_engine_python_vs_r.py` + `verification/01_independent_r_reference.R` (seed `20261218`, R 4.6.1, Python 3.14.7, `scikit-learn` 1.9.1):

- **35/35 scale, subscale, cutoff, longitudinal-change, and batch QC masking checks** across 240 boundary and invalid-entry clinical records: **bit-exact agreement (`max |diff| = 0.0`)**.
- **22/22 statistical and Steyerberg recalibration checks** on the shifted held-out cohort (`n = 225`): **all passed within `1.94 × 10⁻⁸`** (`ROC AUC` diff = `0.0`; `Brier` diff ≤ `5.55 × 10⁻¹⁷`; logistic recalibration `α`/`β` diff ≤ `1.44 × 10⁻⁸`).

Full table: [`verification/cross_engine_table.csv`](../verification/cross_engine_table.csv).

---

## 3. 100-Replicate Monte Carlo Leakage & Recalibration Simulations + Scalability Benchmarks

Executed via `verification/02_monte_carlo_leakage_and_scalability.py` and plotted by `verification/03_plot_bmc_figure3.py`:

- **Worst-case preprocessing & L1 screening leakage (`R = 100`)**: Naive whole-cohort preprocessing inflated internal test AUC by **`+0.0414`** (`N = 250`, *p* = `6.14 × 10⁻¹⁶`) and **`+0.0223`** (`N = 450`, *p* = `1.65 × 10⁻¹⁶`), whereas `lifespacestroke`'s strict train-only pipeline gave unbiased internal estimates (optimism `−0.0048` and `−0.0030`).
- **Longitudinal patient-ID leakage (`R = 100`, 180 patients × 3 visits, residual ICC `0.647`)**: Row-level random splitting leaked a mean of **113.63 patients** across train/test and inflated test AUC by **`+0.0198`** (*p* = `0.0009`), compared with **0 overlapping patients** under `lifespacestroke`'s patient-grouped split.
- **External `+12`-point LSA-C shift recalibration (`R = 100`, `n = 225` held-out)**: Steyerberg logistic recalibration reduced held-out Brier score by **23.14%** (`0.2178 → 0.1674`, *p* = `3.90 × 10⁻¹⁸`), lowered `|CITL|` from `1.5189` to `0.1664`, and restored calibration slope from `0.8216` to **`1.0124`** (*p* = `1.41 × 10⁻¹³`).
- **Scalability & adversarial PII screening**: 50,000-row batch 7-scale scoring + QC completed in **0.188 s** (`16.15 MiB` peak memory); 2,000 AES-256-GCM encrypted SQLite visits + full read + SHA-256 audit-chain verification completed in **2.408 s** (`5.12 MiB`); `validate_no_pii()` caught **132/132 (100%)** adversarial payloads with **0/500 (0%)** clean-record false positives.

Full summaries: [`verification/summary.csv`](../verification/summary.csv) and [`verification/paired_wilcoxon.csv`](../verification/paired_wilcoxon.csv).

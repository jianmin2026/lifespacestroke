# Testing & Independent Verification (`lifespacestroke` v1.0.2)

`lifespacestroke` ships with **112 automated tests** configured with `-W error` (warnings treated as errors) across a four-job GitHub Actions CI matrix (`.github/workflows/ci.yml`: Python 3.10, 3.11, and 3.12 with current `scikit-learn`, plus Python 3.12 with minimum `scikit-learn==1.3.2` and Node.js 20 for frontend browser logic verification), alongside a cross-implementation Python-vs-R and Monte Carlo verification suite in `verification/`.

---

## 1. Automated Unit, Security, Cryptography, CLI, and Browser Tests (112 Tests)

Run all 112 tests locally with zero warnings allowed:

```bash
python3 -W error -m unittest discover -s tests -v
```

| Test Module | Coverage Scope |
| :--- | :--- |
| `tests/test_lifespacestroke.py` | Deterministic scoring and edge boundaries across all seven scales (LSA-C `<=60` vs. `<60`, exact `LSA=60`, M/E/I sub-indices, longitudinal MIC `mcid_threshold` `-5` and `-10` alerts, BI `<100` dependence tiers, TUG `>=15 s`, education-stratified MMSE, reverse-scored GDS-15, indoor/outdoor MFES, three-subscale SSRS `<=22` low support), row-level batch QC masking, Webber heuristic `None` handling, and patient-grouped train/test splits. |
| `tests/test_backend_security_and_analytics.py` | Pseudonymous study ID enforcement, recursive direct-identifier screening (`validate_no_pii`), AES-256-GCM field encryption and same-day AAD tamper detection, PBKDF2-HMAC-SHA256 authentication, three-role RBAC and 15-minute idle timeout, SHA-256 audit-chain tamper detection, `--demo` isolation, fold-isolated L1 tuning and outcome-leakage rejection, nested 5×3 CV, Steyerberg recalibration (apparent vs. held-out with row-content overlap guarding), and non-causal scenario calculations. |
| `tests/test_cli_and_pwa.py` | End-to-end tests of all 9 CLI subcommands (including read-only `verify-audit` non-creation guard), authenticated loopback HTTP API routes, non-loopback rejection guard, and real Node.js execution of the 7-language browser navigation, patient-context switching guards, and DOM-clearing lock screen. |

---

## 2. Cross-Implementation Python vs. R Verification (`57/57 PASS`)

Executed via `verification/01_cross_engine_python_vs_r.py` + `verification/01_independent_r_reference.R` (seed `20261218`, R 4.6.1, Python 3.14.7, `scikit-learn` 1.9.1):

- **35/35 scale, subscale, cutoff, longitudinal-change, and batch QC masking checks** across 240 boundary and invalid-entry clinical records: **bit-exact agreement (`max |diff| = 0.0`)**.
- **22/22 statistical and recalibration checks** passed on the shifted held-out cohort (`n = 225`). The maximum absolute difference was `1.5614 × 10⁻⁸` across all checks, `2.23 × 10⁻¹⁶` or less for ROC AUC and `5.56 × 10⁻¹⁷` or less for Brier score.

Full table: [`verification/cross_engine_table.csv`](../verification/cross_engine_table.csv).

---

## 3. 100-Replicate Monte Carlo Leakage & Recalibration Simulations + Scalability Benchmarks

Executed via `verification/02_monte_carlo_leakage_and_scalability.py` and plotted by `verification/03_plot_bmc_figure3.py`:

- **A. Preprocessing and L1 screening**. Mean paired test AUC differences (naive minus strict) were `+0.04392` (MC SE `0.00361`, N = 250) and `+0.02528` (MC SE `0.00195`, N = 450). Mean strict test minus external AUC was `−0.00438` and `−0.00283`, respectively.
- **B. Repeated patients**. For 180 patients with three visits each (mean residual ICC `0.6470`), row-level splitting shared an average of 113.63 patients across partitions. Grouped splitting shared zero. Mean paired test AUC difference was `+0.03282` (MC SE `0.00553`, two-sided unadjusted p = `7.92 × 10⁻⁷`).
- **C. Recalibration**. After the synthetic 12-point shift, logistic recalibration reduced mean held-out Brier score from `0.21756` to `0.16690` (23.29%) and mean absolute CITL from `1.51211` to `0.16034`. Mean absolute slope error fell from `0.21334` to `0.16840`, improving in 64/100 replicates (paired p = `0.00732`). One same-outcome swap kept duplicate model rows together and preserved both 225-record partitions.
- **D. Scalability and PII screening**. Median runtime across five runs was `0.187 s` for 50,000 batch records and `1.807 s` for 2,000 encrypted SQLite visits including readback and audit verification. Separate tracemalloc runs peaked at 16.15 and 5.11 MiB, respectively. The screen flagged 132/132 constructed payloads and 0/500 clean synthetic records.

Full summaries: [`verification/summary.csv`](../verification/summary.csv) and [`verification/paired_wilcoxon.csv`](../verification/paired_wilcoxon.csv).

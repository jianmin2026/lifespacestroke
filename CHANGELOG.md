# Changelog

## [1.0.2] - 2026-12-19
- Isolate imputation and scaling within inner folds, reject outcome-derived predictors, stratify repeated patients and report temporal fallback accurately.
- Reject shared identifiers and duplicate model rows across recalibration cohorts. Report calibration-in-the-large and expected/observed ratios.
- Verify existing audit databases read-only and exclude visits saved during demo sessions from default exports.
- Correct EPV examples and scenario selection flags. Refresh R checks, Monte Carlo uncertainty estimates, paired improvement counts and figures.

## [1.0.1] - 2026-12-19
### Added
- Comprehensive developer documentation in `docs/API_REFERENCE.md` (full Python API & 9-command CLI reference) and `docs/TESTING_AND_VERIFICATION.md` (100-test breakdown, CI matrix, and independent verification summary).
- Reproducible independent verification suite in `verification/`: Python vs. independent R cross-engine numerical equivalence checks (240 boundary clinical records + shifted recalibration cohort; 57/57 passing), 100-replicate Monte Carlo preprocessing/patient-ID data-leakage and Steyerberg recalibration simulations, and computational scalability + adversarial PII screening benchmarks.
- Neutral figure-reproduction entrypoint `examples/reproduce_figures.py`.
- Live GitHub Actions CI, automated test suite, cross-engine verification, and Zenodo Concept DOI badges in `README.md`.

### Changed
- Updated CI workflow (`.github/workflows/ci.yml`) to execute `examples/reproduce_figures.py` and keep full compatibility across Python 3.10–3.12 and `scikit-learn` 1.3.2 to current releases.

## [1.0.0] - 2026-12-05
### Added
- Deterministic scoring engine for seven geriatric stroke follow-up instruments: LSA-C (0–120 with LSA-M/E/I sub-indices, configurable `<=60` vs `<60` restriction threshold, exact boundary-60 flagging, and longitudinal MCID `-5` / local preset `-10` decline alerts), Barthel Index (BI), Timed Up-and-Go (TUG `>=15 s`), education-stratified MMSE (`<=17`/`<=20`/`<=24`), reverse-scored GDS-15, indoor/outdoor MFES, and three-subscale SSRS, plus range-checked batch CSV quality control.
- Webber-inspired heuristic five-domain barrier profiler (explicitly tagged `webber_inspired_heuristic_unvalidated` with `None` for unobserved domains and independent high-risk clinical alerts), concentric visual plots, and printable bilingual (English/Chinese) follow-up reports.
- Pseudonymized local SQLite WAL longitudinal repository (`ClinicalRepository`) with recursive heuristic direct-identifier screening across API and CLI JSON/CSV inputs, field-level AES-256-GCM encryption bound to per-visit AAD (`visit:<study_id>:<visit_id>:<visit_date>`), PBKDF2-HMAC-SHA256 RBAC (`nurse`, `researcher`, `admin`) with 15-minute idle timeout, explicit `--demo` isolation, and local SHA-256 hash-chained audit verification.
- Leakage-controlled prediction-model development utilities: patient-grouped chronological/stratified splits, paired 5×3 nested stratified CV four-model benchmarking (fixed-OOF bootstrap ΔAUC, continuous NRI, IDI), logistic and intercept-only recalibration with separate apparent and held-out evaluation, and non-causal model-input scenario calculation.
- Offline-first 7-language four-step tablet PWA (`lifespacestroke app`: `EN` default plus `中文`, `FR`, `DE`, `ES`, `JA`, `KO`; three tabs: Assess, Trajectory, Feedback; patient-context switching guards and credential/DOM-clearing lock screen) alongside a 9-command research CLI (`app`, `init-admin`, `demo`, `batch-score`, `benchmark`, `recalibrate`, `simulate`, `verify-audit`, `export-db`).
- Automated `unittest` suite (including real Node.js execution tests for PWA state and i18n), GitHub Actions CI matrix (`scikit-learn` 1.3.2 and current across Python 3.10–3.12), synthetic demo `Dockerfile`, and deterministic manuscript figure/metric reproduction script.

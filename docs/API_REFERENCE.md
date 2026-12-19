# API & CLI Reference (`lifespacestroke` v1.0.2)

This document lists the public Python API exported by `lifespacestroke` (`src/lifespacestroke/__init__.py`) and the 9 research command-line subcommands (`src/lifespacestroke/cli.py`).

---

## Python Public API

### `lifespacestroke.scoring_lsa`

- **`score_lsa(levels: 'Sequence[LSALevelInput | Dict[str, Any]]', cutoff: 'float' = 60.0, inclusive_cutoff: 'bool' = True) -> 'Dict[str, Any]'`** — Compute composite LSA-C (0-120), subscores (LSA-M/I/E), tier, and restriction flag.
- **`evaluate_lsa_change(baseline_score: 'float', followup_score: 'float', mcid_threshold: 'float' = 5.0, high_risk_decline_threshold: 'float' = 10.0) -> 'Dict[str, Any]'`** — Assess longitudinal LSA-C change against minimal important change (MIC, API parameter `mcid_threshold >= 5`) and high-risk decline (`>= 10`).

### `lifespacestroke.scoring_scales`

- **`score_barthel(items_or_total: 'Dict[str, float] | float') -> 'Dict[str, Any]'`** — Score Barthel Index (0-100) from 10 item scores or validated total.
- **`score_tug(seconds: 'float', cutoff: 'float' = 15.0) -> 'Dict[str, Any]'`** — Evaluate Timed Up-and-Go (TUG) against post-stroke threshold (>=15s high risk).
- **`score_mmse(score: 'float', education: 'str') -> 'Dict[str, Any]'`** — Chinese education-stratified MMSE cutoffs (Zhang et al. 1990 / Katzman et al. 1988: <=17 illiterate, <=20 primary, <=24 secondary+).
- **`score_gds15(items_or_total: 'Sequence[int] | float') -> 'Dict[str, Any]'`** — Score GDS-15 (0-15) with automatic reverse scoring for items 1, 5, 7, 11, 13.
- **`score_mfes(items_or_mean: 'Sequence[float] | float', cutoff: 'float' = 8.0) -> 'Dict[str, Any]'`** — Score 14-item Modified Falls Efficacy Scale (MFES, 0-10 mean; indoor 1-10 vs outdoor 11-14).
- **`score_ssrs(items_or_total: 'Dict[str, Any] | float') -> 'Dict[str, Any]'`** — Score Xiao Shuiyuan's 10-item Social Support Rating Scale (SSRS, 12-66).
- **`score_patient_record(record: 'Dict[str, Any]', lsa_cutoff: 'float' = 60.0, inclusive_cutoff: 'bool' = True) -> 'Dict[str, Any]'`** — Score a complete single-patient follow-up record combining all 7 scales and clinical context.
- **`score_cohort_dataframe(df: 'pd.DataFrame', lsa_cutoff: 'float' = 60.0, inclusive_cutoff: 'bool' = True) -> 'Dict[str, Any]'`** — Batch-score a clinical cohort DataFrame and return scored DataFrame + QC summary.

### `lifespacestroke.clinical_profile`

- **`build_webber_profile(scored_patient: 'Dict[str, Any]') -> 'Dict[str, Any]'`** — Map a scored stroke patient onto Webber's 5 mobility determinant domains (0=optimal, 100=high barrier).
- **`generate_nursing_foci(profile: 'Dict[str, Any]', lang: 'str' = 'zh') -> 'List[Dict[str, str]]'`** — An illustrative follow-up organization aid only (unvalidated heuristic; not clinical decision support or triage).
- **`plot_patient_conical_profile(profile: 'Dict[str, Any]', out_path: 'str | Path', title: 'Optional[str]' = None) -> 'Path'`** — Render a 2-panel clinical graphic: (A) Concentric LSA-C Life-Space Rings, (B) Webber 5-Domain Burden Radar.
- **`render_clinical_report_html(profile: 'Dict[str, Any]', risk_prediction: 'Optional[Dict[str, Any]]' = None, lang: 'str' = 'zh') -> 'str'`** — Render a standalone 1-page printable clinical nursing follow-up sheet (HTML).

### `lifespacestroke.security_auth`

- **`validate_study_id(study_id: 'str') -> 'str'`** — Accept only a pseudonymous study code.
- **`validate_no_pii(obj: 'Any', path: 'str' = 'root') -> 'None'`** — Report denied keys and identifier patterns without echoing values.
- **`FieldCipher(key: 'bytes')`** — Versioned AES-256-GCM envelopes bound to a caller-supplied record identity.
- **`hash_password(password: 'str', iterations: 'int' = 200000) -> 'str'`** — Store an independently salted PBKDF2-HMAC-SHA256 password verifier.
- **`verify_password(password: 'str', encoded: 'str') -> 'bool'`** — Verify a plaintext password against an encoded PBKDF2-HMAC-SHA256 hash using constant-time comparison.
- **`SessionManager(idle_timeout_seconds: 'int' = 900)`** — In-process bearer sessions with a sliding monotonic idle timeout.
- **`ROLE_PERMISSIONS`** — Constant (`dict`).
- **`AuthError()`** — Missing, invalid or expired authentication.
- **`PermissionDeniedError()`** — An authenticated user lacks the requested permission.
- **`PIIDetectedError(violations: 'list[str]')`** — The message and violations contain field paths only.

### `lifespacestroke.storage_db`

- **`ClinicalRepository(db_path: 'str | Path', key_path: 'str | Path | None' = None, master_key: 'bytes | None' = None, demo_mode: 'bool' = False)`** — One short-lived SQLite WAL connection per unit of work, with AES-256-GCM field encryption, serialized audited writes, and `verify_audit_chain()` hash-chain verification (`verify_audit_chain_readonly()` for read-only CLI auditing).

### `lifespacestroke.prediction_model`

- **`estimate_sample_size(n_predictors: 'int' = 22, prevalence: 'float' = 0.651, epv: 'float' = 10.0, attrition_rate: 'float' = 0.1) -> 'Dict[str, Any]'`** — Legacy EPV=10 heuristic with attrition. Defaults yield 376 by prevalence and 701 by minority class. For definitive studies see Riley et al. (2020).
- **`build_univariate_table(df: 'pd.DataFrame', outcome_col: 'str', predictors: 'Sequence[str]') -> 'pd.DataFrame'`** — Build normality-routed Table 1 univariate comparison (Welch t / Mann-Whitney U / Chi-sq / Fisher).
- **`fit_and_validate_model(df: 'pd.DataFrame', outcome_col: 'str', predictors: 'Sequence[str]', split_mode: 'str' = 'temporal', date_col: 'Optional[str]' = 'enrollment_date', test_size: 'float' = 0.3, n_bootstrap: 'int' = 200, random_state: 'int' = 42, model_name: 'str' = 'LifeSpace-Stroke LASSO-Logistic v1.0') -> 'Dict[str, Any]'`** — Reject direct outcome/LSA leakage columns, tune L1 strength with fold-isolated median imputation and scaling inside every inner CV fold, and refit on the outer training set (`model_name` is a user-facing bundle label, not the package version). Missing or insufficient dates record `split_mode='stratified_fallback'`.
- **`predict_individual_risk(patient_values: 'Dict[str, Any]', model_bundle: 'Dict[str, Any]') -> 'Dict[str, Any]'`** — Predict individual probability of life-space restriction using any saved/loaded model bundle.
- **`benchmark_prediction_models(df: 'pd.DataFrame', outcome_col: 'str' = 'lsa_restricted', predictors: 'Sequence[str]' = ('age', 'sex_male', 'education_code', 'housing_stairs', 'residence_rural', 'monthly_income', 'assistive_device', 'stroke_hemorrhagic', 'stroke_duration_months', 'nihss', 'comorbidity_count', 'fall_history_1yr', 'bmi', 'bi', 'tug', 'mmse', 'gds15', 'mfes', 'ssrs'), baseline_predictors: 'Sequence[str]' = ('age', 'sex_male', 'nihss'), outer_splits: 'int' = 5, inner_splits: 'int' = 3, n_bootstrap: 'int' = 100, random_state: 'int' = 42) -> 'Dict[str, Any]'`** — Compare paired out-of-fold risks with independent preprocessing in every CV fit.
- **`recalibrate_model_bundle(model_bundle: 'Dict[str, Any]', external_df: 'pd.DataFrame', outcome_col: 'str' = 'lsa_restricted', method: 'str' = 'logistic_recalibration', validation_df: 'pd.DataFrame | None' = None) -> 'Dict[str, Any]'`** — Reject shared identifiers or matching predictor/outcome rows. Report apparent and optional held-out metrics including `citl` and `eo_ratio`.
- **`evaluate_input_scenarios(patient_features: 'Dict[str, Any]', model_bundle: 'Dict[str, Any]', custom_modifications: 'Optional[Dict[str, float]]' = None) -> 'Dict[str, Any]'`** — Compare modeled risks after bounded changes to clinical inputs.
- **`simulate_rehab_interventions(patient_features: 'Dict[str, Any]', model_bundle: 'Dict[str, Any]', custom_modifications: 'Optional[Dict[str, float]]' = None) -> 'Dict[str, Any]'`** — Deprecated alias of `evaluate_input_scenarios`.
- **`save_model_bundle(model_bundle: 'Dict[str, Any]', path: 'str | Path') -> 'Path'`** — Serialize a trained or recalibrated model bundle dictionary to a portable UTF-8 JSON file.
- **`load_model_bundle(path: 'str | Path') -> 'Dict[str, Any]'`** — Load and validate a portable JSON model bundle dictionary from disk.
- **`plot_validation_panel(fit_result: 'Dict[str, Any]', out_path: 'str | Path') -> 'Path'`** — Render a 4-panel TRIPOD+AI validation figure: ROC, Calibration, DCA, and Nomogram Weight Bar.

### `lifespacestroke.synthetic_cohort`

- **`generate_demo_cohort(n: 'int' = 450, seed: 'int' = 2026) -> 'pd.DataFrame'`** — Generate a deterministic synthetic cohort for software testing and demonstration.

### `lifespacestroke.ui_nurse_workbench` (local browser prototype assets)

- **`INDEX_HTML`** — Single-file HTML5/CSS/JavaScript four-step tablet follow-up prototype served via `webapp.py` (no frontend build chain).
- **`PWA_MANIFEST_JSON`** — Static web-app manifest JSON served alongside `INDEX_HTML` (manifest only; no service worker).

---

## Command-Line Interface (`lifespacestroke`)

| Subcommand | Purpose |
| :--- | :--- |
| `lifespacestroke app` | Launch the loopback-default (`127.0.0.1`) offline tablet browser follow-up interface and local HTTP API (`--demo` for explicit synthetic demo mode). |
| `lifespacestroke init-admin` | Initialize an administrator account in a local encrypted SQLite database (prompts for password or reads `--password-stdin`). |
| `lifespacestroke demo` | Generate a synthetic demonstration cohort and run end-to-end scoring/profiling verification. |
| `lifespacestroke batch-score` | Score a cohort CSV across all seven clinical instruments with row-isolated out-of-range QC masking and `LSA <=60` vs. `<60` boundary auditing. |
| `lifespacestroke benchmark` | Execute paired 5×3 nested stratified cross-validation across four model classes with fold-isolated preprocessing, fixed-OOF bootstrap ΔAUC, and point-estimate NRI/IDI. |
| `lifespacestroke recalibrate` | Perform Steyerberg intercept-only or logistic recalibration with row-content overlap guarding, separate apparent and held-out (`--validation`) evaluation, and portable JSON bundle export. |
| `lifespacestroke simulate` | Run non-causal model-input scenario calculations holding non-modifiable demographics fixed (explicitly annotated as non-causal; unselected L1 inputs report `0.0 pp` with `(not selected)`). |
| `lifespacestroke verify-audit` | Verify an existing SQLite audit chain read-only without creating files. Nonempty WAL or rollback journals prevent verification of a potentially stale snapshot. |
| `lifespacestroke export-db` | Export a pseudonymized, direct-identifier-screened cohort CSV (requires researcher/admin authentication; excludes synthetic demo visits by default). |

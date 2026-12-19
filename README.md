# LifeSpace-Stroke (`lifespacestroke`)

**An offline-first Python toolkit for post-stroke life-space scoring, encrypted longitudinal capture, and TRIPOD+AI-aligned leakage-controlled prediction modeling.**

[![CI](https://github.com/jianmin2026/lifespacestroke/actions/workflows/ci.yml/badge.svg)](https://github.com/jianmin2026/lifespacestroke/actions/workflows/ci.yml)
[![Tests](https://img.shields.io/badge/tests-112%20passing-brightgreen.svg)](tests/)
[![Python vs R](https://img.shields.io/badge/Python%20vs%20R-57%2F57%20verified-brightgreen.svg)](verification/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](pyproject.toml)
[![Concept DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24889997.svg)](https://doi.org/10.5281/zenodo.24889997)

> **Archival DOI note:** The badge above links to the Zenodo **Concept DOI** (`10.5281/zenodo.24889997`), which resolves to the latest archived release. For release-specific citations, use the versioned Zenodo DOI recorded on the corresponding GitHub Release page.

---

## Overview

`lifespacestroke` (v1.0.2) unifies deterministic scoring and batch quality control for seven post-stroke rehabilitation instruments—**Life-Space Assessment (LSA-C)**, **Barthel Index (BI)**, **Timed Up-and-Go (TUG)**, **education-stratified MMSE**, **reverse-scored GDS-15**, **indoor/outdoor MFES**, and **three-subscale SSRS**—with an offline-first tablet follow-up prototype, encrypted local SQLite longitudinal persistence, and a leakage-controlled prediction-modeling command-line interface (CLI).

1. **Deterministic Scoring, Batch QC & Heuristic Profiling (`scoring_lsa.py`, `scoring_scales.py`, `clinical_profile.py`)**: Exact boundary validation (`LSA ≤ 60` vs. `< 60` with exact `LSA = 60` flagging; `LSA-M/E/I` reach indices; longitudinal minimal important change [MIC, API parameter `mcid_threshold`] `−5` and high-risk `−10` alerts; Barthel Index dependence `< 100` across four severity tiers; TUG `≥ 15.0 s`; education-stratified Chinese MMSE cutoffs; GDS-15 five-item reverse scoring; MFES indoor/outdoor gap; three SSRS subscales with low support `≤ 22`), row-isolated out-of-range batch masking, concentric life-space plots, and an explicitly tagged unvalidated Webber-inspired visual summary (`webber_inspired_heuristic_unvalidated`).
2. **Offline-First Tablet Follow-Up Prototype (`ui_nurse_workbench.py`, `webapp.py`)**: Served locally via Python's standard-library `http.server` on loopback (`127.0.0.1`) with **no frontend build chain (no Node.js/npm)** and zero external network calls beyond loopback. Includes a 4-step touch-oriented browser prototype (web-app `manifest.json` only; no service worker; 7 developer-translated UI navigation languages; English/Chinese clinical scale wording), TUG timer, LSA-C steppers, longitudinal scalable vector graphics (SVG) trajectories, non-causal input-scenario sliders, and Document Object Model (DOM) credential/record clearing on logout.
3. **Encrypted Local Longitudinal Storage & Access Control (`security_auth.py`, `storage_db.py`)**: ASCII pseudonymous study IDs, recursive heuristic direct-identifier screening across API and CLI JSON/CSV payloads (`132/132` constructed adversarial catch rate, `0/500` clean synthetic false positives), field-level **AES-256-GCM** encryption bound to per-visit Additional Authenticated Data (AAD: `visit:<study_id>:<visit_id>:<visit_date>`) using a 256-bit key (`LIFESPACE_MASTER_KEY` or adjacent `0600` `<db>.key` file), **PBKDF2-HMAC-SHA256** (200,000 iterations) authentication, three-role RBAC (`nurse`, `researcher`, `admin`) with 15-minute idle timeout, explicit `--demo` isolation, and a read-only local **SHA-256** hash-chained audit log verifier (`verify-audit` / `ClinicalRepository.verify_audit_chain()`).
4. **TRIPOD+AI-Aligned Prediction Modeling & Recalibration (`prediction_model.py`, `cli.py`)**: Patient-grouped chronological or stratified splits (rejecting incomplete patient IDs and blocking direct outcome columns such as `lsa_total` / `lsa_restricted`), strictly fold-isolated median imputation, scaling, and L1 screening inside both `fit_and_validate_model()` and paired **5 × 3 nested stratified CV** across four model classes with fixed-OOF paired bootstrap ΔAUC and point-estimate NRI/IDI, Steyerberg intercept-only and logistic **model recalibration** with row-content overlap guarding and separate apparent and held-out evaluation (`--validation`), Decision Curve Analysis (DCA), and non-causal model-input scenario calculation.

---

## Installation & Quick Start

```bash
pip install -e .

# 1. Run all 112 automated tests (zero warnings)
python3 -W error -m unittest discover -s tests -v

# 2. Initialize a local administrator account (prompts for password or accepts --password-stdin)
lifespacestroke init-admin --db ./local.db --username admin --department "Rehab Unit"

# 3. Launch the local loopback-only tablet prototype (http://127.0.0.1:8765)
lifespacestroke app --host 127.0.0.1 --port 8765 --db ./local.db

# Optional: launch explicit synthetic demonstration mode (DO NOT enter real patient data)
lifespacestroke app --host 127.0.0.1 --port 8765 --demo

# 4. Reproduce synthetic demonstration figures and benchmark metrics
python3 examples/reproduce_figures.py --outdir ./reproduced_outputs
```

---

## Research CLI Commands

```bash
# Paired 5x3 nested CV benchmark on synthetic (or --input CSV) cohort
lifespacestroke benchmark --out-dir ./benchmark_out

# Logistic or intercept-only model updating (apparent and optional --validation held-out metrics)
lifespacestroke recalibrate --method logistic_recalibration --out-model recalibrated.json
# Optional held-out evaluation on an independent CSV:
# lifespacestroke recalibrate --external update.csv --validation heldout.csv --out-model recalibrated.json

# Non-causal model-input scenario calculation (no number-needed-to-treat or causal claims)
lifespacestroke simulate --tug 14.5 --mfes 9.0 --gds15 3 --ssrs 31

# Range-checked batch CSV scoring with LSA <=60 vs <60 boundary audit
lifespacestroke batch-score examples/sample_clinical_cohort_template.csv --out scored.csv

# Read-only local SHA-256 audit hash-chain continuity check
lifespacestroke verify-audit --db ./local.db

# Pseudonymized, direct-identifier-screened cohort CSV export (excludes synthetic demo visits by default)
lifespacestroke export-db --db ./local.db --username <RESEARCHER> --out pseudonymized.csv
```

---

## Documentation, Testing & Independent Verification

- **[Python API & CLI Reference](docs/API_REFERENCE.md)** — Exported public Python function/class signatures and all 9 CLI subcommands.
- **[Testing & Independent Verification Report](docs/TESTING_AND_VERIFICATION.md)** — Breakdown of all **112 automated tests** (`tests/`), GitHub Actions CI matrix (`.github/workflows/ci.yml`), **57/57 Python vs. R cross-implementation verification** (`max |diff| = 0` on all 35 scale/QC checks; `≤ 1.57 × 10⁻⁸` on all 22 statistical metrics), **100-replicate Monte Carlo leakage & Steyerberg recalibration simulations**, and **50,000-row scalability & 132/132 PII screening benchmarks**.
- **[Independent Verification Scripts & Outputs](verification/README.md)** — Deterministic Python and R scripts reproducing all cross-engine verification and Monte Carlo simulation tables/figures.
- **[Clinical Cohort Data Dictionary](docs/DATA_DICTIONARY.md)** — Variable schemas, valid ranges, and instrument definitions.
- **[Security Architecture & Threat-Model Boundaries](docs/SECURITY_AND_COMPLIANCE.md)** — Explicit local trust boundary, encryption scope, and institutional deployment prerequisites.

---

## Scope & Licensing Disclaimers

- **Synthetic Verification Only:** Built-in synthetic datasets, cross-engine verifications, and Monte Carlo simulations validate computational correctness and methodological behavior; they do not establish real-world clinical predictive performance, causal treatment efficacy, or medical-device regulatory clearance. Prospective clinical validation and formal nurse usability testing are required prior to routine clinical deployment.
- **Third-Party Instrument Permissions:** The MIT License applies strictly to the `lifespacestroke` source code. Copyrighted MMSE item prompts are intentionally excluded (users enter numeric total scores `0–30` under their own license); clinical users remain responsible for obtaining any applicable permissions for third-party instruments.
- **Demo Container Notice:** The bundled `Dockerfile` launches in explicit synthetic `--demo` HTTP mode without TLS and must not be exposed to clinical networks or used with real patient data.

# LifeSpace-Stroke (`lifespacestroke`)

**An open-source Python toolkit for post-stroke life-space assessment, pseudonymized longitudinal tracking, and prediction-model development.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](pyproject.toml)

## Overview

`lifespacestroke` combines deterministic scoring for seven clinical instruments—**Life-Space Assessment (LSA-C)**, **Barthel Index (BI)**, **Timed Up-and-Go (TUG)**, **education-stratified MMSE**, **GDS-15 with automatic reverse scoring**, **indoor/outdoor MFES**, and **SSRS with three subscales**—with a locally hosted tablet follow-up interface, pseudonymized SQLite longitudinal storage, and a research command-line interface (CLI).

1. **Multilingual Four-Step Tablet Follow-Up Interface (`lifespacestroke app`)**: Touch-optimized local PWA (`127.0.0.1` loopback default; no external CDN calls) with a **7-language interface** (`EN` default, `中文`, `FR`, `DE`, `ES`, `JA`, `KO`; automatic browser-language detection and top-bar switcher, while clinical instrument items and printable reports use standardized English or Chinese wording), TUG timer, expandable BI and GDS-15 checklists (with mode synchronization), five-ring LSA-C cards, Webber-inspired heuristic profiling (unvalidated), longitudinal SVG trajectories, non-causal model-input scenario sliders, patient-context switching guards, credential/DOM-clearing session lock screen, and a user feedback form.
2. **Pseudonymized Local Longitudinal Storage (`security_auth.py`, `storage_db.py`)**: ASCII pseudonymous study IDs, recursive heuristic screening for selected direct identifiers across both API and CLI JSON/CSV inputs, field-level **AES-256-GCM** encryption of demographic and visit payloads bound to per-visit AAD (`visit:<study_id>:<visit_id>:<visit_date>`), **PBKDF2-HMAC-SHA256** (200,000 iterations, constant-time comparison) authentication, three-role RBAC (`nurse`, `researcher`, `admin`) covering storage, audit, export, and model training/loading/export routes with 15-minute idle expiration, opt-in demonstration isolation (`--demo`), and a local **SHA-256** hash-chained audit log (`verify_audit_chain()`).
3. **Research Analytics CLI (`prediction_model.py`, `cli.py`)**: Range-checked batch CSV quality control (including item-level LSA validation), patient-grouped chronological or stratified splits (requiring complete patient identifiers when IDs are supplied), paired **5×3 nested stratified CV** across four model configurations (Baseline-Only, Penalized Logistic [L1/L2 grid], Random Forest, Gradient Boosting), logistic and intercept-only **model recalibration** with separate apparent and held-out evaluation (`--validation`), and non-causal **model-input scenario analysis**.

## Installation & Quick Start

```bash
pip install -e .

# 1. Run all 100 automated unit, security, cryptography, CLI, UI, and API tests
python3 -W error -m unittest discover -s tests -v

# 2. Initialize a local administrator account (prompts for password or accepts --password-stdin)
lifespacestroke init-admin --db ./local.db --username admin --department "Rehab Unit"

# 3. Launch the local loopback-only tablet interface (http://127.0.0.1:8765)
lifespacestroke app --host 127.0.0.1 --port 8765 --db ./local.db

# Optional: launch explicit synthetic demonstration mode (DO NOT enter real patient data)
lifespacestroke app --host 127.0.0.1 --port 8765 --demo

# 4. Reproduce all synthetic demonstration figures and metrics
python3 examples/reproduce_softwarex_figures.py --outdir ./reproduced_outputs
```

## Research CLI Commands

```bash
# Paired 5x3 nested CV benchmark on synthetic (or --input CSV) cohort
lifespacestroke benchmark --out-dir ./benchmark_out

# Logistic or intercept-only model updating (apparent and optional --validation held-out metrics)
lifespacestroke recalibrate --method logistic_recalibration --out-model recalibrated.json
# Optional held-out evaluation on an independent CSV:
# lifespacestroke recalibrate --external update.csv --validation heldout.csv --out-model recalibrated.json

# Non-causal model-input scenario calculation (no NNT / no causal treatment claims)
lifespacestroke simulate --tug 14.5 --mfes 9.0 --gds15 3 --ssrs 31

# Range-checked batch CSV scoring with LSA <=60 vs <60 boundary audit
lifespacestroke batch-score examples/sample_clinical_cohort_template.csv --out scored.csv

# Local SHA-256 audit hash-chain continuity check
lifespacestroke verify-audit --db ./local.db

# De-identified cohort CSV export (excludes synthetic demo visits by default; prompts or accepts --password-stdin)
lifespacestroke export-db --db ./local.db --username <RESEARCHER> --out deid.csv
```

## Documentation & Scope Disclaimers

- [Clinical Cohort Data Dictionary](docs/DATA_DICTIONARY.md)
- [Security Architecture & Threat-Model Boundaries](docs/SECURITY_AND_COMPLIANCE.md)
- **Synthetic Demonstration Only:** Built-in synthetic datasets and models demonstrate software functionality; they do not establish clinical predictive performance, causal treatment effects, or regulatory compliance.
- **Third-Party Instrument Permissions:** The MIT License applies to the software source code only. Users deploying clinical scales (such as MMSE) in patient care or studies remain responsible for complying with applicable instrument licensing requirements.
- **Demo Container Notice:** The bundled `Dockerfile` runs in explicit synthetic `--demo` HTTP mode without TLS and must not be exposed to clinical networks or used with real patient records.

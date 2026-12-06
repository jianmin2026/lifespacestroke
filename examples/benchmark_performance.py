#!/usr/bin/env python3
"""Runtime scalability and LSA-C cutoff boundary sensitivity benchmark for SoftwareX."""
from __future__ import annotations
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lifespacestroke import generate_demo_cohort, score_cohort_dataframe, fit_and_validate_model
from lifespacestroke.cli import DEFAULT_PREDICTORS


def main():
    # 1. Batch scoring scalability benchmark (n = 5,000 records)
    df_large = generate_demo_cohort(n=5000, seed=2026)
    t0 = time.perf_counter()
    res_inc = score_cohort_dataframe(df_large, lsa_cutoff=60.0, inclusive_cutoff=True)
    dt_batch = time.perf_counter() - t0

    res_lt = score_cohort_dataframe(df_large, lsa_cutoff=60.0, inclusive_cutoff=False)

    # 2. End-to-end leakage-free temporal modeling benchmark (n = 450, 200 bootstrap resamples)
    df_450 = generate_demo_cohort(n=450, seed=2026)
    t1 = time.perf_counter()
    fit = fit_and_validate_model(df_450, "lsa_restricted", DEFAULT_PREDICTORS, split_mode="temporal", n_bootstrap=200, random_state=42)
    dt_model = time.perf_counter() - t1

    out = {
        "batch_n": 5000,
        "batch_scoring_seconds": round(dt_batch, 4),
        "records_per_second": round(5000.0 / max(dt_batch, 1e-6), 1),
        "boundary_lsa_eq_60_count": res_inc["qc"]["lsa_boundary_count"],
        "restricted_rate_le_60_pct": res_inc["qc"]["lsa_restricted_rate_pct"],
        "restricted_rate_lt_60_pct": res_lt["qc"]["lsa_restricted_rate_pct"],
        "modeling_n": 450,
        "modeling_bootstrap_200_seconds": round(dt_model, 4),
        "temporal_test_auc": fit["model_bundle"]["validation_metrics"]["test_auc"],
    }
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

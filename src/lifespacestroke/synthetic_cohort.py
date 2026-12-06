"""Clinically calibrated synthetic benchmark cohort generator matching the thesis study protocol.

Generates 450 community-dwelling older stroke survivors (enrolled Oct 2025 - May 2026) with all
22 protocol variables, 7 clinical instruments, realistic ~65% LSA-C <= 60 restriction prevalence,
and mild missingness for reproducible software verification and tutorial demonstrations.
Clearly labeled as synthetic benchmark data (not real patient records).
"""
from __future__ import annotations
import numpy as np
import pandas as pd


def generate_demo_cohort(n: int = 450, seed: int = 2026) -> pd.DataFrame:
    """Generate a realistic synthetic geriatric stroke life-space benchmark dataset."""
    rng = np.random.default_rng(seed)

    dates = pd.date_range("2025-10-01", "2026-05-31", periods=n)
    age = np.clip(rng.normal(70.5, 6.8, size=n), 60, 89).round(1)
    sex_male = rng.binomial(1, 0.56, size=n)
    edu_idx = rng.choice([0, 1, 2], size=n, p=[0.20, 0.38, 0.42])  # illiterate, primary, secondary_plus
    edu_labels = np.array(["illiterate", "primary", "secondary_plus"])[edu_idx]
    housing_stairs = rng.binomial(1, 0.44, size=n)  # 1=walk-up stairs, 0=elevator
    residence_rural = rng.binomial(1, 0.36, size=n)
    monthly_income = np.clip(rng.lognormal(mean=8.0, sigma=0.55, size=n), 800, 15000).round(0)
    assistive_device = rng.binomial(1, 0.34, size=n)
    stroke_hemorrhagic = rng.binomial(1, 0.28, size=n)
    stroke_duration_months = np.clip(rng.gamma(shape=3.0, scale=10.0, size=n) + 12.0, 12, 120).round(0)
    nihss = np.clip(rng.poisson(lam=4.2, size=n), 0, 18)
    comorbidity_count = np.clip(rng.poisson(lam=2.3, size=n), 0, 7)
    fall_history_1yr = rng.binomial(1, 0.27, size=n)
    bmi = np.clip(rng.normal(24.3, 3.1, size=n), 17.5, 34.5).round(1)

    # Correlated functional / cognitive / psychosocial instruments
    latent_frailty = (
        0.06 * (age - 70.0)
        + 0.20 * nihss
        + 0.22 * comorbidity_count
        + 0.55 * fall_history_1yr
        + 0.40 * assistive_device
        + rng.normal(0, 0.75, size=n)
    )
    bi = np.clip(90.0 - 9.5 * latent_frailty + rng.normal(0, 6.5, size=n), 25, 100).round(0)
    tug = np.clip(11.8 + 2.8 * latent_frailty + rng.normal(0, 2.2, size=n), 6.5, 38.0).round(1)
    mmse = np.clip(22.5 + 1.8 * edu_idx - 1.1 * latent_frailty + rng.normal(0, 2.5, size=n), 10, 30).round(0)
    gds15 = np.clip(3.8 + 1.5 * latent_frailty + 0.8 * housing_stairs + rng.normal(0, 2.0, size=n), 0, 15).round(0)
    mfes = np.clip(8.3 - 0.95 * latent_frailty - 0.65 * fall_history_1yr + rng.normal(0, 0.85, size=n), 1.5, 10.0).round(2)
    ssrs = np.clip(35.0 - 2.4 * latent_frailty - 2.2 * residence_rural + rng.normal(0, 6.0, size=n), 14, 62).round(0)

    # Generate continuous LSA-C (0-120) calibrated to ~65% restriction (<=60, Tashiro et al. 2019)
    lsa_continuous = (
        59.5
        - 0.35 * (age - 70.0)
        + 0.25 * (bi - 75.0)
        - 1.10 * (tug - 14.0)
        - 1.25 * (gds15 - 5.0)
        + 3.10 * (mfes - 7.5)
        + 0.45 * (ssrs - 33.0)
        + 0.65 * (mmse - 23.0)
        - 7.5 * housing_stairs
        - 4.5 * fall_history_1yr
        + rng.normal(0, 14.5, size=n)
    )
    lsa_total = np.clip(lsa_continuous, 6.0, 114.0).round(1)
    lsa_restricted = (lsa_total <= 60.0).astype(int)

    df = pd.DataFrame({
        "patient_id": [f"SIM-{i:04d}" for i in range(1, n + 1)],
        "enrollment_date": dates.strftime("%Y-%m-%d"),
        "age": age,
        "sex_male": sex_male,
        "education": edu_labels,
        "education_code": edu_idx,
        "housing_stairs": housing_stairs,
        "residence_rural": residence_rural,
        "monthly_income": monthly_income,
        "assistive_device": assistive_device,
        "stroke_hemorrhagic": stroke_hemorrhagic,
        "stroke_duration_months": stroke_duration_months,
        "nihss": nihss,
        "comorbidity_count": comorbidity_count,
        "fall_history_1yr": fall_history_1yr,
        "bmi": bmi,
        "bi": bi,
        "tug": tug,
        "mmse": mmse,
        "gds15": gds15,
        "mfes": mfes,
        "ssrs": ssrs,
        "lsa_total": lsa_total,
        "lsa_restricted": lsa_restricted,
    })

    # Inject mild realistic clinical missingness (~3%) into non-outcome predictors to demonstrate safe imputation
    for col in ("tug", "mfes", "ssrs", "monthly_income"):
        miss_idx = rng.choice(n, size=max(1, int(n * 0.03)), replace=False)
        df.loc[miss_idx, col] = np.nan

    return df

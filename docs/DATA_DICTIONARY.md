# Clinical Cohort Data Dictionary (`lifespacestroke`)

Use this dictionary when preparing hospital follow-up spreadsheets (CSV, UTF-8) for batch quality control (`lifespacestroke batch-score`) or leakage-free risk prediction modeling. Special missing codes (`777`, `888`, `999`, `-99`, `-999`) are automatically converted to `NA`.

| Column Name | Type / Range | Description & Coding |
|---|---|---|
| `patient_id` | string | Pseudonymous ASCII study ID (e.g., `HOSP-001`) |
| `enrollment_date` | `YYYY-MM-DD` | Outpatient/home-visit assessment date (used for temporal 7:3 validation) |
| `age` | numeric (`>=60`) | Age in years |
| `sex_male` | binary (`0/1`) | `1` = Male, `0` = Female |
| `education` | string | `illiterate` (MMSE cutoff `<=17`), `primary` (`<=20`), `secondary_plus` (`<=24`) |
| `education_code` | integer (`0/1/2`) | `0` = illiterate, `1` = primary, `2` = secondary or above |
| `housing_stairs` | binary (`0/1`) | `1` = walk-up stairs without elevator, `0` = elevator / ground floor |
| `residence_rural` | binary (`0/1`) | `1` = rural/suburban, `0` = urban |
| `monthly_income` | numeric (CNY) | Household monthly income per capita or total (consistent within cohort) |
| `assistive_device` | binary (`0/1`) | `1` = uses cane/walker/wheelchair, `0` = none |
| `stroke_hemorrhagic` | binary (`0/1`) | `1` = hemorrhagic stroke, `0` = ischemic stroke |
| `stroke_duration_months` | numeric (`>=12`) | Time since stroke onset in months |
| `nihss` | numeric (`0–42`) | Admission NIH Stroke Scale score |
| `comorbidity_count` | integer (`>=0`) | Count of chronic comorbidities (hypertension, diabetes, CHD, arthritis, etc.) |
| `fall_history_1yr` | binary (`0/1`) | `1` = fall within past 12 months, `0` = none |
| `bmi` | numeric | Body mass index (kg/m²) |
| `bi` | numeric (`0–100`) | Barthel Index total score (`<100` flagged as any dependence across mild 61–99, moderate 41–60, and severe ≤40 tiers) |
| `tug` | numeric (seconds) | Timed Up-and-Go test (`>=15.0` flagged as impaired/high fall risk) |
| `mmse` | numeric (`0–30`) | Mini-Mental State Examination total score |
| `gds15` | numeric (`0–15`) | 15-item Geriatric Depression Scale total score (`>=5` positive screen) |
| `mfes` | numeric (`0–10`) | 14-item Modified Falls Efficacy Scale mean score (`<8.0` fear of falling) |
| `ssrs` | numeric (`12–66`) | Social Support Rating Scale total score (`<=22` low support) |
| `lsa_total` | numeric (`0–120`) | Composite LSA-C score (or supply item columns `ls1_reached, ls1_freq, ls1_ind ... ls5_ind`) |
| `lsa_restricted` | binary (`0/1`) | Binary outcome (`1` if `lsa_total <= 60`); automatically derived during `batch-score`, required as an input column for `benchmark` |

"""Standardized clinical instrument scoring matching the stroke life-space study protocol.

Implemented instruments:
1. Barthel Index (BI, 10 items, 0-100)
2. Timed Up-and-Go (TUG, seconds; stroke cutoff >= 15s)
3. Mini-Mental State Examination (MMSE, 0-30; education-stratified cutoffs <=17 / <=20 / <=24)
4. Geriatric Depression Scale-15 (GDS-15, 0-15; reverse-scored items 1, 5, 7, 11, 13)
5. Modified Falls Efficacy Scale (MFES, 14 items, 0-10 mean; indoor 1-10 vs outdoor 11-14; <8 fear)
6. Social Support Rating Scale (SSRS, Xiao Shuiyuan 10 items, 12-66; 3 sub-dimensions)
"""
from __future__ import annotations
from numbers import Real
from typing import Any, Dict, Iterable, List, Optional, Sequence
import numpy as np
import pandas as pd

from .scoring_lsa import _valid_item_value, score_lsa, SPECIAL_MISSING_CODES

GDS15_REVERSE_INDICES = {1, 5, 7, 11, 13}  # 1-based item numbers scored 1 when answered "No" (0)

BARTHEL_MAX = {
    "feeding": 10,
    "bathing": 5,
    "grooming": 5,
    "dressing": 10,
    "bowels": 10,
    "bladder": 10,
    "toilet": 10,
    "transfers": 15,
    "mobility": 15,
    "stairs": 10,
}

EDUCATION_MMSE_CUTOFFS = {
    "illiterate": 17,
    "primary": 20,
    "secondary_plus": 24,
}


def _sanitize_number(val: Any) -> Optional[float]:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    if isinstance(val, str) and not val.strip():
        return None
    if isinstance(val, (bool, np.bool_)):
        raise ValueError("Expected a numeric score.")
    f = float(val)
    if not np.isfinite(f):
        raise ValueError("Expected a finite number.")
    if f in SPECIAL_MISSING_CODES:
        return None
    return f


def score_barthel(items_or_total: Dict[str, float] | float) -> Dict[str, Any]:
    """Score Barthel Index (0-100) from 10 item scores or validated total."""
    if isinstance(items_or_total, dict):
        total = 0.0
        for key, max_v in BARTHEL_MAX.items():
            v = _sanitize_number(items_or_total.get(key))
            if v is None:
                raise ValueError(f"Missing Barthel item: {key}")
            if not (0.0 <= v <= max_v):
                raise ValueError(f"Barthel item '{key}' out of range [0, {max_v}]: {v}")
            total += v
    else:
        v = _sanitize_number(items_or_total)
        if v is None or not (0.0 <= v <= 100.0):
            raise ValueError(f"Barthel total must be in [0, 100]: {items_or_total}")
        total = v

    if total == 100:
        tier, tier_zh = "Independent (100)", "完全自理 (100)"
    elif total >= 61:
        tier, tier_zh = "Mild dependence (61-99)", "轻度依赖 (61-99)"
    elif total >= 41:
        tier, tier_zh = "Moderate dependence (41-60)", "中度依赖 (41-60)"
    else:
        tier, tier_zh = "Severe dependence (<=40)", "重度依赖 (≤40)"
    return {"bi_total": round(total, 1), "bi_tier": tier, "bi_tier_zh": tier_zh, "bi_dependent": total < 100}


def score_tug(seconds: float, cutoff: float = 15.0) -> Dict[str, Any]:
    """Evaluate Timed Up-and-Go (TUG) against post-stroke threshold (>=15s high risk)."""
    v = _sanitize_number(seconds)
    if v is None or v <= 0 or v > 300:
        raise ValueError(f"TUG seconds must be in (0, 300]: {seconds}")
    impaired = v >= cutoff
    return {
        "tug_seconds": round(v, 2),
        "tug_impaired": impaired,
        "tug_status": "Impaired mobility / elevated fall risk (>=15s)" if impaired else "Higher functional mobility (<15s)",
        "tug_status_zh": "移动受限/高跌倒风险 (≥15秒)" if impaired else "移动能力较好 (<15秒)",
    }


def score_mmse(score: float, education: str) -> Dict[str, Any]:
    """Chinese education-stratified MMSE cutoffs (Zhang et al. 1990 / Katzman et al. 1988: <=17 illiterate, <=20 primary, <=24 secondary+)"""
    v = _sanitize_number(score)
    if v is None or not (0.0 <= v <= 30.0):
        raise ValueError(f"MMSE score must be in [0, 30]: {score}")
    edu_key = str(education).strip().lower()
    aliases = {
        "文盲": "illiterate",
        "未受教育": "illiterate",
        "illiterate": "illiterate",
        "小学": "primary",
        "primary": "primary",
        "中学及以上": "secondary_plus",
        "初中及以上": "secondary_plus",
        "secondary": "secondary_plus",
        "secondary_plus": "secondary_plus",
        "higher": "secondary_plus",
    }
    norm_edu = aliases.get(edu_key)
    if norm_edu is None:
        raise ValueError(f"Unknown education level '{education}'. Expected illiterate / primary / secondary_plus.")
    cutoff = EDUCATION_MMSE_CUTOFFS[norm_edu]
    impaired = v <= cutoff
    return {
        "mmse_score": round(v, 1),
        "education_stratum": norm_edu,
        "mmse_cutoff": cutoff,
        "cognitive_impairment": impaired,
        "mmse_status": f"Cognitive impairment (<={cutoff})" if impaired else f"Normal (>{cutoff})",
        "mmse_status_zh": f"认知障碍 (≤{cutoff}分)" if impaired else f"认知正常 (>{cutoff}分)",
    }


def score_gds15(items_or_total: Sequence[int] | float) -> Dict[str, Any]:
    """Score GDS-15 (0-15) with automatic reverse scoring for items 1, 5, 7, 11, 13.

    When passing 15 binary responses (1 = Yes, 0 = No), items 1, 5, 7, 11, and 13
    contribute 1 point if answered No (0); all other items contribute 1 point if Yes (1).
    """
    if isinstance(items_or_total, (list, tuple, np.ndarray)):
        if len(items_or_total) != 15:
            raise ValueError(f"GDS-15 requires exactly 15 items; got {len(items_or_total)}")
        total = 0
        for idx, raw in enumerate(items_or_total, start=1):
            v = int(raw) if isinstance(raw, (bool, np.bool_)) else _sanitize_number(raw)
            if v not in {0.0, 1.0}:
                raise ValueError(f"GDS-15 item {idx} must be 0 (No) or 1 (Yes); got {raw}")
            if idx in GDS15_REVERSE_INDICES:
                total += 1 if v == 0.0 else 0
            else:
                total += 1 if v == 1.0 else 0
    else:
        v = _sanitize_number(items_or_total)
        if v is None or not (0.0 <= v <= 15.0):
            raise ValueError(f"GDS-15 total must be in [0, 15]: {items_or_total}")
        total = int(round(v))

    if total <= 4:
        tier, tier_zh = "Normal (0-4)", "正常 (0-4)"
    elif total <= 9:
        tier, tier_zh = "Depressive symptoms (5-9)", "有抑郁症状 (5-9)"
    else:
        tier, tier_zh = "Probable depression (10-15)", "抑郁症倾向 (10-15)"
    return {
        "gds15_total": total,
        "gds15_positive": total >= 5,
        "gds15_tier": tier,
        "gds15_tier_zh": tier_zh,
    }


def score_mfes(items_or_mean: Sequence[float] | float, cutoff: float = 8.0) -> Dict[str, Any]:
    """Score 14-item Modified Falls Efficacy Scale (MFES, 0-10 mean; indoor 1-10 vs outdoor 11-14)."""
    if isinstance(items_or_mean, (list, tuple, np.ndarray)):
        if len(items_or_mean) != 14:
            raise ValueError(f"MFES requires 14 items; got {len(items_or_mean)}")
        vals = []
        for idx, raw in enumerate(items_or_mean, start=1):
            v = _sanitize_number(raw)
            if v is None or not (0.0 <= v <= 10.0):
                raise ValueError(f"MFES item {idx} must be in [0, 10]; got {raw}")
            vals.append(v)
        mean_all = float(np.mean(vals))
        indoor_mean = float(np.mean(vals[:10]))
        outdoor_mean = float(np.mean(vals[10:]))
    else:
        v = _sanitize_number(items_or_mean)
        if v is None or not (0.0 <= v <= 10.0):
            raise ValueError(f"MFES mean must be in [0, 10]: {items_or_mean}")
        mean_all = v
        indoor_mean = None
        outdoor_mean = None

    fear = mean_all < cutoff
    outdoor_gap = None
    if indoor_mean is not None and outdoor_mean is not None:
        outdoor_gap = round(indoor_mean - outdoor_mean, 2)

    return {
        "mfes_mean": round(mean_all, 2),
        "mfes_indoor_mean": round(indoor_mean, 2) if indoor_mean is not None else None,
        "mfes_outdoor_mean": round(outdoor_mean, 2) if outdoor_mean is not None else None,
        "mfes_indoor_outdoor_gap": outdoor_gap,
        "fear_of_falling": fear,
        "mfes_status": f"Fear of falling (<{cutoff})" if fear else f"Adequate falls efficacy (>={cutoff})",
        "mfes_status_zh": f"存在跌倒恐惧 (<{cutoff}分)" if fear else f"跌倒效能较好 (≥{cutoff}分)",
    }


def score_ssrs(items_or_total: Dict[str, Any] | float) -> Dict[str, Any]:
    """Score Xiao Shuiyuan's 10-item Social Support Rating Scale (SSRS, 12-66).

    Item scoring per Xiao (1994):
    - Objective support = item2 + item6_count + item7_count
    - Subjective support = item1 + item3 + item4 + item5_sum
    - Support utilization = item8 + item9 + item10
    """
    if isinstance(items_or_total, dict):
        # Item 5 is supplied as the sum of its five sub-items.
        req_single = ["item1", "item2", "item3", "item4", "item8", "item9", "item10"]
        vals = {}
        for k in req_single:
            v = items_or_total.get(k)
            if not isinstance(v, Real) or isinstance(v, bool) or not (1.0 <= v <= 4.0):
                raise ValueError(f"SSRS {k} must be in [1, 4]; got {items_or_total.get(k)}")
            vals[k] = float(v)

        item5 = items_or_total.get("item5")
        if not isinstance(item5, Real) or not (5.0 <= item5 <= 20.0):
            raise ValueError(f"SSRS item5 sum must be in [5, 20]; got {items_or_total.get('item5')}")

        def _count_sources(raw: Any, name: str) -> float:
            if isinstance(raw, (list, tuple, set)):
                if len(raw) > 9 or any(v is None or isinstance(v, str) and not v.strip() for v in raw):
                    raise ValueError(f"SSRS {name} requires up to nine non-empty sources.")
                return float(len(raw))
            if not isinstance(raw, Real) or isinstance(raw, bool) or not (0 <= raw <= 9) or raw != int(raw):
                raise ValueError(f"SSRS {name} requires an explicit integer count in [0, 9].")
            return float(raw)

        i6 = _count_sources(items_or_total.get("item6"), "item6")
        i7 = _count_sources(items_or_total.get("item7"), "item7")

        objective = round(vals["item2"] + i6 + i7, 1)
        subjective = round(vals["item1"] + vals["item3"] + vals["item4"] + item5, 1)
        utilization = round(vals["item8"] + vals["item9"] + vals["item10"], 1)
        total = round(objective + subjective + utilization, 1)
    else:
        v = _sanitize_number(items_or_total)
        if v is None or not (12.0 <= v <= 66.0):
            raise ValueError(f"SSRS total must be in [12, 66]: {items_or_total}")
        total = round(v, 1)
        objective = None
        subjective = None
        utilization = None

    assert 12.0 <= total <= 66.0
    if total <= 22:
        tier, tier_zh = "Low social support (12-22)", "低社会支持 (12-22)"
    elif total <= 44:
        tier, tier_zh = "Moderate social support (23-44)", "中等社会支持 (23-44)"
    else:
        tier, tier_zh = "High social support (45-66)", "高社会支持 (45-66)"

    return {
        "ssrs_total": total,
        "ssrs_objective": objective,
        "ssrs_subjective": subjective,
        "ssrs_utilization": utilization,
        "ssrs_low": total <= 22,
        "ssrs_tier": tier,
        "ssrs_tier_zh": tier_zh,
    }


def score_patient_record(record: Dict[str, Any], lsa_cutoff: float = 60.0, inclusive_cutoff: bool = True) -> Dict[str, Any]:
    """Score a complete single-patient follow-up record combining all 7 scales and clinical context."""
    out: Dict[str, Any] = {
        "patient_id": str(record.get("patient_id", "ANON")),
        "age": _sanitize_number(record.get("age")),
        "sex": record.get("sex", "unknown"),
        "education": record.get("education", "secondary_plus"),
        "housing": record.get("housing"),       # stairs / elevator
        "residence": record.get("residence"),      # rural / urban
        "monthly_income": _sanitize_number(record.get("monthly_income")),
        "insurance": record.get("insurance", "urban_employee"),
        "assistive_device": bool(record.get("assistive_device", False)),
        "stroke_type": record.get("stroke_type", "ischemic"),
        "stroke_duration_months": _sanitize_number(record.get("stroke_duration_months")),
        "nihss": _sanitize_number(record.get("nihss")),
        "comorbidity_count": _sanitize_number(record.get("comorbidity_count")),
        "fall_history_1yr": bool(record["fall_history_1yr"]) if record.get("fall_history_1yr") is not None else None,
        "bmi": _sanitize_number(record.get("bmi")),
    }

    if "lsa_levels" in record and record["lsa_levels"] is not None:
        out.update(score_lsa(record["lsa_levels"], cutoff=lsa_cutoff, inclusive_cutoff=inclusive_cutoff))
    elif record.get("lsa_total") is not None:
        raw = record["lsa_total"]
        if not isinstance(raw, Real) or isinstance(raw, bool) or not 0 <= raw <= 120:
            raise ValueError("LSA total must be a finite number in [0, 120].")
        tot = float(raw)
        out["lsa_total"] = tot
        out["restricted"] = (tot <= lsa_cutoff) if inclusive_cutoff else (tot < lsa_cutoff)
        out["boundary_at_cutoff"] = (tot == lsa_cutoff)

    if "bi" in record and record["bi"] is not None:
        out.update(score_barthel(record["bi"]))
    if "tug" in record and record["tug"] is not None:
        out.update(score_tug(record["tug"]))
    if "mmse" in record and record["mmse"] is not None:
        out.update(score_mmse(record["mmse"], out["education"]))
    if "gds15" in record and record["gds15"] is not None:
        out.update(score_gds15(record["gds15"]))
    if "mfes" in record and record["mfes"] is not None:
        out.update(score_mfes(record["mfes"]))
    if "ssrs" in record and record["ssrs"] is not None:
        out.update(score_ssrs(record["ssrs"]))

    return out


def score_cohort_dataframe(
    df: pd.DataFrame,
    lsa_cutoff: float = 60.0,
    inclusive_cutoff: bool = True,
) -> Dict[str, Any]:
    """Batch-score a clinical cohort DataFrame and return scored DataFrame + QC summary."""
    work = df.copy()
    # Replace special missing codes cleanly across numeric columns
    for col in work.select_dtypes(include=[np.number]).columns:
        work[col] = work[col].where(~work[col].isin(SPECIAL_MISSING_CODES), np.nan)

    # Compute LSA if item columns exist (ls1_reached, ls1_freq, ls1_ind ... ls5_*)
    item_cols_present = all(
        f"ls{k}_{s}" in work.columns for k in range(1, 6) for s in ("reached", "freq", "ind")
    )
    invalid_counts = {}
    invalid_rows = 0
    if item_cols_present:
        outputs = ("lsa_total", "lsa_m", "lsa_i", "lsa_e")
        scores = {name: [] for name in outputs}
        for _, row in work.iterrows():
            levels = []
            invalid = False
            for k in range(1, 6):
                level = {"level": k}
                for suffix, field in (("reached", "reached"), ("freq", "frequency"), ("ind", "independence")):
                    column = f"ls{k}_{suffix}"
                    value = row[column]
                    if isinstance(value, str):
                        try:
                            value = float(value) if value.strip() else None
                        except ValueError:
                            pass
                    if pd.api.types.is_scalar(value) and (pd.isna(value) or value in SPECIAL_MISSING_CODES):
                        value = None
                    level[field] = value
                    valid = _valid_item_value(field, value)
                    if value is not None and not valid:
                        invalid_counts[column] = invalid_counts.get(column, 0) + 1
                        invalid = True
                    if field == "reached" and not (valid and value):
                        break
                levels.append(level)
            invalid_rows += int(invalid)
            try:
                result = score_lsa(levels, cutoff=lsa_cutoff, inclusive_cutoff=inclusive_cutoff)
            except ValueError:
                result = {}
            for name in outputs:
                scores[name].append(result.get(name, np.nan))
        for name in outputs:
            work[name] = scores[name]

    out_of_range_counts = {}
    for col, (lower, upper) in {
        "lsa_total": (0, 120), "bi": (0, 100), "tug": (0, 300), "mmse": (0, 30),
        "gds15": (0, 15), "mfes": (0, 10), "ssrs": (12, 66),
    }.items():
        if col not in work:
            continue
        values = pd.to_numeric(work[col], errors="coerce").astype(float)
        values = values.mask(values.isin(SPECIAL_MISSING_CODES))
        valid = values.between(lower, upper, inclusive="right" if col == "tug" else "both")
        out_of_range_counts[col] = int((values.notna() & ~valid).sum())
        work[col] = values.where(valid)

    if "lsa_total" in work.columns:
        if inclusive_cutoff:
            work["lsa_restricted"] = np.where(work["lsa_total"].notna(), (work["lsa_total"] <= lsa_cutoff).astype(int), np.nan)
        else:
            work["lsa_restricted"] = np.where(work["lsa_total"].notna(), (work["lsa_total"] < lsa_cutoff).astype(int), np.nan)
        work["lsa_boundary_60"] = (work["lsa_total"] == lsa_cutoff).astype(int).where(work["lsa_total"].notna())

    if "mmse" in work.columns and "education" in work.columns:
        cog_flags = []
        for s, e in zip(work["mmse"], work["education"]):
            if pd.isna(s) or pd.isna(e):
                cog_flags.append(np.nan)
            else:
                cog_flags.append(int(score_mmse(float(s), str(e))["cognitive_impairment"]))
        work["cognitive_impairment"] = cog_flags

    if "tug" in work.columns:
        work["tug_impaired"] = np.where(work["tug"].notna(), (work["tug"] >= 15.0).astype(int), np.nan)
    if "gds15" in work.columns:
        work["gds15_positive"] = np.where(work["gds15"].notna(), (work["gds15"] >= 5.0).astype(int), np.nan)
    if "mfes" in work.columns:
        work["fear_of_falling"] = np.where(work["mfes"].notna(), (work["mfes"] < 8.0).astype(int), np.nan)
    if "ssrs" in work.columns:
        work["ssrs_low"] = np.where(work["ssrs"].notna(), (work["ssrs"] <= 22.0).astype(int), np.nan)

    qc = {
        "n_rows": int(len(work)),
        "out_of_range_counts": out_of_range_counts,
        "lsa_item_invalid_counts": invalid_counts,
        "invalid_lsa_item_rows": invalid_rows,
        "missing_counts": {k: int(v) for k, v in work.isna().sum().items() if v > 0},
        "lsa_restricted_count": int(work["lsa_restricted"].sum()) if "lsa_restricted" in work.columns else 0,
        "lsa_restricted_rate_pct": round(float(work["lsa_restricted"].mean() * 100), 2) if "lsa_restricted" in work.columns and work["lsa_restricted"].notna().any() else None,
        "lsa_boundary_count": int(work["lsa_boundary_60"].sum()) if "lsa_boundary_60" in work.columns else 0,
    }
    return {"data": work, "qc": qc}

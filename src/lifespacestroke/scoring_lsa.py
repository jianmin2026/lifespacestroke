"""UAB / Chinese Life-Space Assessment (LSA-C) scoring, sub-indices, and longitudinal change alerts.

References:
- Baker PS, Bodner EV, Allman RM. J Am Geriatr Soc. 2003;51(11):1610-1614.
- Ji M, Zhou Y, Liao J, et al. Arch Gerontol Geriatr. 2015;61(2):301-306.
- Kennedy RE, et al. J Am Geriatr Soc. 2019;67(3):565-569 (MCID >= 5 points).
- Grace JM, Naiker J. Health SA Gesondheid. 2022;27 (decline >= 10 points).
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from numbers import Real
from typing import Dict, List, Optional, Sequence, Any

import numpy as np

VALID_FREQUENCIES = {0, 1, 2, 3, 4}
VALID_INDEPENDENCE = {0.0, 1.0, 1.5, 2.0}
SPECIAL_MISSING_CODES = {777, 888, 999, -99, -999}


@dataclass(frozen=True)
class LSALevelInput:
    """Single concentric life-space level (1 to 5)."""
    level: int
    reached: bool
    frequency: int = 0          # 1: <1/wk, 2: 1-3/wk, 3: 4-6/wk, 4: daily
    independence: float = 0.0   # 1.0: personal help, 1.5: equipment, 2.0: independent


def _valid_item_value(field: str, value: Any) -> bool:
    if isinstance(value, (bool, np.bool_)):
        return field == "reached"
    if not isinstance(value, Real):
        return False
    return value in {
        "level": (1, 2, 3, 4, 5), "reached": (0, 1),
        "frequency": (1, 2, 3, 4), "independence": (1, 1.5, 2),
    }[field]


def score_lsa(
    levels: Sequence[LSALevelInput | Dict[str, Any]],
    cutoff: float = 60.0,
    inclusive_cutoff: bool = True,
) -> Dict[str, Any]:
    """Compute composite LSA-C (0-120), subscores (LSA-M/I/E), tier, and restriction flag.

    Parameters
    ----------
    levels : sequence of 5 level dicts or LSALevelInput
        Each entry defines level (1..5), reached (bool/0/1), frequency (1..4 if reached),
        and independence (1.0, 1.5, or 2.0 if reached).
    cutoff : float, default 60.0
        Restriction threshold (typically 60 in geriatric stroke rehabilitation).
    inclusive_cutoff : bool, default True
        If True, restricted when score <= cutoff (aligns with Ji et al. / LSA-C grading);
        if False, restricted when score < cutoff. Both boundary cases are flagged when score == cutoff.
    """
    if len(levels) != 5:
        raise ValueError(f"LSA requires exactly 5 concentric levels; received {len(levels)}.")

    parsed: List[LSALevelInput] = []
    seen = set()
    for item in levels:
        fields = asdict(item) if isinstance(item, LSALevelInput) else item
        if not isinstance(fields, dict):
            raise ValueError("Each LSA level must be a mapping or LSALevelInput.")
        level = fields.get("level")
        reached = fields.get("reached")
        for field in ("level", "reached"):
            if not _valid_item_value(field, fields.get(field)):
                raise ValueError(f"Invalid LSA {field} at level {level}.")
        if level in seen:
            raise ValueError(f"Duplicate LSA level: {level}")
        seen.add(level)
        frequency, independence = 0, 0.0
        if reached:
            for field in ("frequency", "independence"):
                if not _valid_item_value(field, fields.get(field)):
                    raise ValueError(f"Invalid LSA {field} at level {level}.")
            frequency = int(fields["frequency"])
            independence = float(fields["independence"])
        parsed.append(LSALevelInput(int(level), bool(reached), frequency, independence))

    parsed.sort(key=lambda x: x.level)
    level_scores: Dict[str, float] = {}
    lsa_m = 0
    lsa_e = 0
    lsa_i = 0

    for lvl in parsed:
        if lvl.reached:
            sub = float(lvl.level * lvl.frequency * lvl.independence)
            lsa_m = max(lsa_m, lvl.level)
            if lvl.independence >= 1.5:
                lsa_e = max(lsa_e, lvl.level)
            if lvl.independence == 2.0:
                lsa_i = max(lsa_i, lvl.level)
        else:
            sub = 0.0
        level_scores[f"ls{lvl.level}_score"] = sub

    total = round(sum(level_scores.values()), 2)
    if total <= 40.0:
        tier, tier_zh = "Lowest (0-40)", "最低水平 (0-40)"
    elif total <= 60.0:
        tier, tier_zh = "Low (41-60)", "较低水平 (41-60)"
    elif total <= 80.0:
        tier, tier_zh = "Moderate (61-80)", "中等水平 (61-80)"
    else:
        tier, tier_zh = "High (81-120)", "高水平 (81-120)"

    restricted = (total <= cutoff) if inclusive_cutoff else (total < cutoff)
    boundary_flag = (total == cutoff)

    return {
        "lsa_total": total,
        **level_scores,
        "lsa_m": lsa_m,
        "lsa_e": lsa_e,
        "lsa_i": lsa_i,
        "mobility_tier": tier,
        "mobility_tier_zh": tier_zh,
        "restricted": restricted,
        "cutoff_used": cutoff,
        "inclusive_cutoff": inclusive_cutoff,
        "boundary_at_cutoff": boundary_flag,
        "levels": [asdict(x) for x in parsed],
    }


def evaluate_lsa_change(
    baseline_score: float,
    followup_score: float,
    mcid_threshold: float = 5.0,
    high_risk_decline_threshold: float = 10.0,
) -> Dict[str, Any]:
    """Assess longitudinal LSA-C change against MCID (>=5) and high-risk decline (>=10)."""
    if not (0.0 <= baseline_score <= 120.0 and 0.0 <= followup_score <= 120.0):
        raise ValueError("LSA scores must lie within [0, 120].")
    delta = round(float(followup_score) - float(baseline_score), 2)
    if delta <= -high_risk_decline_threshold:
        status, status_zh = "High-risk decline", "高危衰退预警 (下降≥10分)"
        alert_level = "red"
    elif delta <= -mcid_threshold:
        status, status_zh = "Clinically meaningful decline (MCID)", "临床有意义下降 (下降≥5分)"
        alert_level = "amber"
    elif delta >= mcid_threshold:
        status, status_zh = "Clinically meaningful improvement", "临床有意义改善 (提升≥5分)"
        alert_level = "green"
    else:
        status, status_zh = "Stable", "基本稳定"
        alert_level = "neutral"

    return {
        "baseline_lsa": float(baseline_score),
        "followup_lsa": float(followup_score),
        "delta_lsa": delta,
        "mcid_decline": delta <= -mcid_threshold,
        "high_risk_decline": delta <= -high_risk_decline_threshold,
        "status": status,
        "status_zh": status_zh,
        "alert_level": alert_level,
    }

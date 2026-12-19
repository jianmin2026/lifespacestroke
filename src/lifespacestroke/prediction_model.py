"""Leakage-controlled TRIPOD+AI clinical prediction modeling, validation, DCA, nomogram, and JSON model export."""
from __future__ import annotations
from copy import deepcopy
from inspect import signature
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import brentq
from scipy.special import expit, logit
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score, roc_curve
from sklearn.model_selection import (
    GridSearchCV, ShuffleSplit, StratifiedShuffleSplit, StratifiedGroupKFold, StratifiedKFold, train_test_split,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def estimate_sample_size(
    n_predictors: int = 22,
    prevalence: float = 0.651,
    epv: float = 10.0,
    attrition_rate: float = 0.10,
) -> Dict[str, Any]:
    """Legacy EPV=10 heuristic with attrition (defaults: 376 by prevalence, 701 by minority class)."""
    if not (0.01 < prevalence < 0.99):
        raise ValueError("prevalence must lie in (0.01, 0.99)")
    limiting_prop = min(prevalence, 1.0 - prevalence)
    n_protocol_prevalence = math.ceil((n_predictors * epv / prevalence) / (1.0 - attrition_rate))
    n_conservative_minority = math.ceil((n_predictors * epv / limiting_prop) / (1.0 - attrition_rate))
    return {
        "n_predictors": n_predictors,
        "prevalence": prevalence,
        "epv_target": epv,
        "attrition_rate": attrition_rate,
        "min_sample_protocol_formula": n_protocol_prevalence,
        "min_sample_minority_event_conservative": n_conservative_minority,
        "note": (
            f"Legacy EPV={epv:g} heuristic, rounded up after attrition adjustment: "
            f"{n_protocol_prevalence} by event prevalence and {n_conservative_minority} by minority class. "
            "For definitive studies, use modern sample-size criteria from Riley et al. (2020)."
        ),
    }


def build_univariate_table(
    df: pd.DataFrame,
    outcome_col: str,
    predictors: Sequence[str],
) -> pd.DataFrame:
    """Build normality-routed Table 1 univariate comparison (Welch t / Mann-Whitney U / Chi-sq / Fisher)."""
    sub = df.dropna(subset=[outcome_col]).copy()
    y = sub[outcome_col].astype(int)
    rows = []
    for col in predictors:
        if col not in sub.columns:
            continue
        s = sub[col]
        valid_mask = s.notna()
        s_valid = s[valid_mask]
        y_valid = y[valid_mask]
        g0 = s_valid[y_valid == 0]
        g1 = s_valid[y_valid == 1]

        is_binary_or_cat = (s_valid.dtype == "object") or (s_valid.nunique() <= 4)
        if is_binary_or_cat:
            ct = pd.crosstab(s_valid, y_valid)
            if ct.shape == (2, 2):
                chi2, p_chi, _, expected = stats.chi2_contingency(ct, correction=False)
                if (expected < 5).any():
                    _, pval = stats.fisher_exact(ct)
                    test_name = "Fisher exact"
                else:
                    pval = p_chi
                    test_name = "Pearson chi-square"
                pos_level = ct.index[-1]
                s0 = f"{int(ct.loc[pos_level, 0])} ({100*ct.loc[pos_level, 0]/len(g0):.1f}%)"
                s1 = f"{int(ct.loc[pos_level, 1])} ({100*ct.loc[pos_level, 1]/len(g1):.1f}%)"
            else:
                chi2, pval, _, _ = stats.chi2_contingency(ct, correction=False)
                test_name = "Pearson chi-square"
                s0 = f"n={len(g0)}"
                s1 = f"n={len(g1)}"
            rows.append({
                "Variable": col, "Type": "Categorical", "Observed_N": int(valid_mask.sum()),
                "Unrestricted_0": s0, "Restricted_1": s1, "Test": test_name, "p_value": round(float(pval), 4),
            })
        else:
            # Shapiro-Wilk normality routing on sample <= 5000
            p_norm0 = stats.shapiro(g0.iloc[:500])[1] if len(g0) >= 3 else 0.0
            p_norm1 = stats.shapiro(g1.iloc[:500])[1] if len(g1) >= 3 else 0.0
            if p_norm0 > 0.05 and p_norm1 > 0.05:
                _, pval = stats.ttest_ind(g0, g1, equal_var=False)
                s0 = f"{g0.mean():.2f} ± {g0.std(ddof=1):.2f}"
                s1 = f"{g1.mean():.2f} ± {g1.std(ddof=1):.2f}"
                test_name = "Welch t-test"
            else:
                _, pval = stats.mannwhitneyu(g0, g1, alternative="two-sided")
                q0 = np.percentile(g0, [25, 50, 75])
                q1 = np.percentile(g1, [25, 50, 75])
                s0 = f"{q0[1]:.2f} [{q0[0]:.2f}, {q0[2]:.2f}]"
                s1 = f"{q1[1]:.2f} [{q1[0]:.2f}, {q1[2]:.2f}]"
                test_name = "Mann-Whitney U"
            rows.append({
                "Variable": col, "Type": "Continuous", "Observed_N": int(valid_mask.sum()),
                "Unrestricted_0": s0, "Restricted_1": s1, "Test": test_name, "p_value": round(float(pval), 4),
            })
    return pd.DataFrame(rows)


def _compute_vif(X_df: pd.DataFrame) -> Dict[str, float]:
    X = X_df.to_numpy(dtype=float)
    vifs = {}
    for j, col in enumerate(X_df.columns):
        y_j = X[:, j]
        others = np.delete(X, j, axis=1)
        if others.shape[1] == 0:
            vifs[col] = 1.0
            continue
        A = np.column_stack([np.ones(len(y_j)), others])
        beta, *_ = np.linalg.lstsq(A, y_j, rcond=None)
        pred = A @ beta
        ss_res = float(np.sum((y_j - pred) ** 2))
        ss_tot = float(np.sum((y_j - np.mean(y_j)) ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
        vifs[col] = round(1.0 / max(1.0 - r2, 1e-6), 2)
    return vifs


def _hosmer_lemeshow(y_true: np.ndarray, y_prob: np.ndarray, g: int = 10) -> Tuple[float, float]:
    order = np.argsort(y_prob)
    y_s = y_true[order]
    p_s = y_prob[order]
    groups = np.array_split(np.arange(len(y_s)), min(g, max(3, len(y_s) // 10)))
    stat = 0.0
    used = 0
    for idx in groups:
        if len(idx) == 0:
            continue
        obs1 = y_s[idx].sum()
        obs0 = len(idx) - obs1
        exp1 = np.clip(p_s[idx].sum(), 1e-6, len(idx) - 1e-6)
        exp0 = len(idx) - exp1
        stat += (obs1 - exp1) ** 2 / exp1 + (obs0 - exp0) ** 2 / exp0
        used += 1
    df = max(1, used - 2)
    return round(float(stat), 3), round(float(stats.chi2.sf(stat, df)), 4)


def _lr_reg(c_value: float) -> Dict[str, float]:
    """Return alpha=1/C on scikit-learn>=1.10 and C on earlier versions."""
    if "alpha" in signature(LogisticRegression).parameters:
        return {"alpha": 1.0 / float(c_value)}
    return {"C": float(c_value)}


def _l1_solver() -> str:
    """Use newton-cd on scikit-learn>=1.10 (where liblinear is deprecated) and liblinear earlier."""
    return "newton-cd" if "alpha" in signature(LogisticRegression).parameters else "liblinear"


def _calibration_slope_intercept(y_true: np.ndarray, y_prob: np.ndarray) -> Tuple[float, float]:
    p_clip = np.clip(y_prob, 1e-6, 1.0 - 1e-6)
    lp = np.log(p_clip / (1.0 - p_clip)).reshape(-1, 1)
    lr = LogisticRegression(solver="lbfgs", **_lr_reg(1e6))
    lr.fit(lp, y_true)
    return round(float(lr.intercept_[0]), 3), round(float(lr.coef_[0][0]), 3)


def _compute_dca(y_true: np.ndarray, y_prob: np.ndarray, thresholds: Optional[np.ndarray] = None) -> pd.DataFrame:
    if thresholds is None:
        thresholds = np.linspace(0.05, 0.85, 81)
    n = len(y_true)
    prev = float(np.mean(y_true))
    rows = []
    for pt in thresholds:
        pred_pos = y_prob >= pt
        tp = float(np.sum((pred_pos == 1) & (y_true == 1)))
        fp = float(np.sum((pred_pos == 1) & (y_true == 0)))
        nb_model = (tp / n) - (fp / n) * (pt / (1.0 - pt))
        nb_all = prev - (1.0 - prev) * (pt / (1.0 - pt))
        rows.append({
            "threshold": round(float(pt), 3),
            "nb_model": float(nb_model),
            "nb_all": float(nb_all),
            "nb_none": 0.0,
            "high_risk_per_1000": float(np.mean(pred_pos) * 1000.0),
            "true_pos_per_1000": float((tp / n) * 1000.0),
        })
    return pd.DataFrame(rows)


def _patient_groups(df: pd.DataFrame, required_rows: pd.Index | None = None) -> np.ndarray | None:
    # When both identifiers exist, keep rows connected by either identifier together.
    parents = list(range(len(df)))

    def root(index: int) -> int:
        while index != parents[index]:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    identified = np.zeros(len(df), dtype=bool)
    for field in ("study_id", "patient_id"):
        if field not in df:
            continue
        first: dict[Any, int] = {}
        for index, value in enumerate(df[field]):
            if pd.notna(value) and str(value).strip():
                identified[index] = True
                value = str(value).strip()
                parents[root(index)] = root(first.setdefault(value, index))
    required = identified if required_rows is None else identified[required_rows]
    if not required.any():
        return None
    if not required.all():
        raise ValueError("Incomplete patient identifiers: every row must have a valid study_id or patient_id.")
    return np.array([root(index) for index in range(len(df))])


def _validation_split(
    work: pd.DataFrame, y: np.ndarray, groups: np.ndarray | None, dates: pd.Series | None,
    test_size: float, random_state: int,
) -> tuple[np.ndarray, np.ndarray]:
    row = np.arange(len(work))
    repeated = groups is not None and np.unique(groups).size < len(work)
    if dates is not None:
        order = dates.sort_values(kind="stable").index.to_numpy()
        if repeated:
            group_order = pd.unique(groups[order])
            cut = int(round(len(group_order) * (1.0 - test_size)))
            train_rows = np.isin(groups[order], group_order[:cut])
            return order[train_rows], order[~train_rows]
        cut = int(round(len(order) * (1.0 - test_size)))
        return order[:cut], order[cut:]
    if repeated:
        # Stratify patients by their fraction of positive visits. Preserve the
        # requested group count even when 1/test_size is not an integer.
        ids, inverse = np.unique(groups, return_inverse=True)
        rates = np.bincount(inverse, weights=y) / np.bincount(inverse)
        strata = np.digitize(rates, [0.25, 0.75])
        counts = np.unique(strata, return_counts=True)[1]
        n_test = math.ceil(len(ids) * test_size)
        can_stratify = counts.min() >= 2 and min(n_test, len(ids) - n_test) >= len(counts)
        splitter = StratifiedShuffleSplit if can_stratify else ShuffleSplit
        candidates = splitter(n_splits=32, test_size=test_size, random_state=random_state)

        def partitions():
            for _, heldout in candidates.split(ids, strata):
                mask = np.isin(inverse, heldout)
                yield row[~mask], row[mask]

        def imbalance(pair):
            tr, te = pair
            return (min(np.unique(y[tr]).size, np.unique(y[te]).size) < 2,
                    abs(y[tr].mean() - y[te].mean()) + abs(len(te) / len(y) - test_size))

        return min(partitions(), key=imbalance)
    return train_test_split(row, test_size=test_size, stratify=y, random_state=random_state)


def _l1_model(c: float, random_state: int) -> LogisticRegression:
    penalty = signature(LogisticRegression).parameters.get("penalty")
    options = ({"l1_ratio": 1.0} if penalty is None or penalty.default == "deprecated"
               else {"penalty": "l1"})
    return LogisticRegression(solver=_l1_solver(), max_iter=2000, random_state=random_state,
                              **_lr_reg(c), **options)


def _best_l1_c(folds, random_state: int) -> float:
    """Maximize mean fold AUC, breaking ties in favor of stronger regularization."""
    grid = np.logspace(-2, 1, 20)
    scores = []
    for train_x, train_y, valid_x, valid_y in folds:
        scores.append([
            roc_auc_score(valid_y, _l1_model(c, random_state).fit(train_x, train_y).decision_function(valid_x))
            for c in grid
        ])
    return float(grid[np.argmax(np.mean(scores, axis=0))])


def _preprocessor() -> Pipeline:
    return Pipeline([
        ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
        ("scaler", StandardScaler()),
    ])


def _check_predictors(predictors: Sequence[str], outcome_col: str) -> None:
    forbidden = {outcome_col, "lsa_total", "lsa_restricted", "lsa_restricted_lt60", "lsa_boundary_60"}
    if forbidden.intersection(predictors):
        raise ValueError("Specify clinical predictors independently of the outcome and LSA total.")


def fit_and_validate_model(
    df: pd.DataFrame,
    outcome_col: str,
    predictors: Sequence[str],
    split_mode: str = "temporal",
    date_col: Optional[str] = "enrollment_date",
    test_size: float = 0.30,
    n_bootstrap: int = 200,
    random_state: int = 42,
    model_name: str = "LifeSpace-Stroke LASSO-Logistic v1.0",
) -> Dict[str, Any]:
    """Leakage-controlled modeling pipeline: train-only imputation, LASSO selection, Logistic refit, and validation.

    Imputers, scalers, and LASSO feature selectors are fitted only on the training split.
    """
    _check_predictors(predictors, outcome_col)
    if split_mode not in {"temporal", "stratified", "random"}:
        raise ValueError("Unknown validation split mode.")
    if not 0 < test_size < 1 or n_bootstrap < 1:
        raise ValueError("Test size must be between 0 and 1 and n_bootstrap must be positive.")
    df = df.reset_index(drop=True)
    work, y = _binary_outcomes(df, outcome_col)
    all_groups = _patient_groups(df, work.index)
    groups = all_groups[work.index] if all_groups is not None else None
    dates = None
    if split_mode == "temporal" and date_col and date_col in work:
        dates = pd.to_datetime(df[date_col], format="mixed", errors="coerce", utc=True)
        if all_groups is not None:
            dates = dates.groupby(all_groups).transform("min")
        dates = dates.loc[work.index].reset_index(drop=True)
    if split_mode == "temporal" and (dates is None or dates.isna().any() or dates.nunique() < 2):
        dates = None
        split_mode = "stratified_fallback"
    train, test = _validation_split(work, y, groups, dates, test_size, random_state)
    train_df, test_df = work.iloc[train], work.iloc[test]
    y_train, y_test = y[train], y[test]
    if np.unique(y_train).size != 2 or np.unique(y_test).size != 2:
        raise ValueError("Training and test sets must each contain events and non-events.")
    if groups is not None and np.intersect1d(groups[train], groups[test]).size:
        raise RuntimeError("Patient groups overlap between the training and test sets.")

    feats = [c for c in predictors if c in train_df and train_df[c].notna().any()]
    if len(feats) < 2:
        raise ValueError("Need at least 2 valid numeric predictors in the training split.")
    X_train_raw = train_df[feats].astype(float)

    # Reuse only transformations fitted on the current inner training fold across C values.
    cv = min(5, int(np.bincount(y_train).min()))
    if cv < 2:
        raise ValueError("Feature selection requires at least two training events and non-events.")
    if groups is not None and np.unique(groups[train]).size < len(train):
        # Every inner validation fold must also keep visits together and support ROC AUC.
        train_groups = groups[train]
        cv_splits = None
        for n_splits in range(min(cv, np.unique(train_groups).size), 1, -1):
            splitter = StratifiedGroupKFold(n_splits, shuffle=True, random_state=random_state)
            splits = list(splitter.split(X_train_raw, y_train, train_groups))
            if all(np.unique(y_train[tr]).size == np.unique(y_train[va]).size == 2 for tr, va in splits):
                cv_splits = splits
                break
        if cv_splits is None:
            raise ValueError("Insufficient class diversity across patient groups for feature selection.")
    else:
        splitter = StratifiedKFold(cv, shuffle=True, random_state=random_state)
        cv_splits = splitter.split(X_train_raw, y_train)

    def inner_folds():
        for tr, va in cv_splits:
            prep = _preprocessor()
            tr_x = prep.fit_transform(X_train_raw.iloc[tr])
            va_x = prep.transform(X_train_raw.iloc[va])
            yield tr_x, y_train[tr], va_x, y_train[va]

    best_c = _best_l1_c(inner_folds(), random_state)
    prep = _preprocessor()
    train_scaled = prep.fit_transform(X_train_raw)
    imputer = prep.named_steps["imputer"]
    X_train_imp = X_train_raw.fillna(dict(zip(feats, imputer.statistics_)))
    vifs = _compute_vif(X_train_imp)
    coefs_std = _l1_model(best_c, random_state).fit(train_scaled, y_train).coef_[0]
    selected = [f for f, c in zip(feats, coefs_std) if abs(c) > 0.05]
    if len(selected) < 3:
        top_idx = np.argsort(np.abs(coefs_std))[::-1][: min(6, len(feats))]
        selected = [feats[i] for i in top_idx]

    # Step 3: Fit interpretable multivariable logistic regression on selected features (raw clinical units)
    scaler_sel = StandardScaler()
    X_tr_s = scaler_sel.fit_transform(X_train_imp[selected])
    final_lr = LogisticRegression(solver="lbfgs", max_iter=2000, random_state=random_state, **_lr_reg(10.0))
    final_lr.fit(X_tr_s, y_train)
    X_test_imp = pd.DataFrame(imputer.transform(test_df[feats].astype(float)), columns=feats)
    X_te_s = scaler_sel.transform(X_test_imp[selected])

    # Convert standardized coefficients back to raw clinical units for transparent bedside equation & nomogram
    raw_coefs = final_lr.coef_[0] / scaler_sel.scale_
    raw_intercept = float(final_lr.intercept_[0] - np.sum(final_lr.coef_[0] * scaler_sel.mean_ / scaler_sel.scale_))

    p_train = final_lr.predict_proba(X_tr_s)[:, 1]
    p_test = final_lr.predict_proba(X_te_s)[:, 1]

    # Bootstrap the held-out predictions, keeping each patient’s visits together.
    rng = np.random.default_rng(random_state)
    boot_test_aucs = []
    clusters = None
    if groups is not None:
        test_groups = groups[test]
        clusters = list(pd.Series(test_groups).groupby(test_groups).indices.values())
    for _ in range(n_bootstrap):
        if clusters is None:
            idx = rng.integers(len(y_test), size=len(y_test))
        else:
            draw = rng.integers(len(clusters), size=len(clusters))
            idx = np.concatenate([clusters[i] for i in draw])
        if len(np.unique(y_test[idx])) < 2:
            continue
        boot_test_aucs.append(roc_auc_score(y_test[idx], p_test[idx]))

    train_auc = float(roc_auc_score(y_train, p_train))
    test_auc = float(roc_auc_score(y_test, p_test))
    test_auc_ci = [round(bound, 3) for bound in _percentile_interval(np.array(boot_test_aucs))] if boot_test_aucs else None
    cal_int, cal_slope = _calibration_slope_intercept(y_test, p_test)
    hl_stat, hl_p = _hosmer_lemeshow(y_test, p_test)
    brier_train = round(float(brier_score_loss(y_train, p_train)), 4)
    brier_test = round(float(brier_score_loss(y_test, p_test)), 4)
    dca_df = _compute_dca(y_test, p_test)

    # Nomogram point table (scaled so maximum clinical span = 100 points)
    spans = {}
    ranges = {}
    for f, b in zip(selected, raw_coefs):
        q05, q95 = float(np.percentile(X_train_imp[f], 5)), float(np.percentile(X_train_imp[f], 95))
        ranges[f] = [round(q05, 3), round(q95, 3)]
        spans[f] = abs(b * (q95 - q05))
    max_span = max(spans.values()) if spans else 1.0
    nomogram_rows = []
    for f, b in zip(selected, raw_coefs):
        pts_max = round(100.0 * spans[f] / max(max_span, 1e-6), 1)
        nomogram_rows.append({
            "feature": f,
            "beta_raw": round(float(b), 4),
            "odds_ratio": round(float(np.exp(b)), 3),
            "range_p5_p95": ranges[f],
            "max_nomogram_points": pts_max,
        })

    # Portable model bundle for hot-loading into the bedside clinical calculator
    medians = {f: round(float(val), 4) for f, val in zip(feats, imputer.statistics_)}
    model_bundle = {
        "model_name": model_name,
        "outcome": outcome_col,
        "split_mode": split_mode,
        "lasso_c": best_c,
        "n_train": int(len(y_train)),
        "events_train": int(y_train.sum()),
        "n_test": int(len(y_test)),
        "events_test": int(y_test.sum()),
        "selected_features": selected,
        "intercept_raw": round(raw_intercept, 6),
        "coefficients_raw": {f: round(float(b), 6) for f, b in zip(selected, raw_coefs)},
        "train_medians": {f: medians[f] for f in selected},
        "nomogram_table": nomogram_rows,
        "validation_metrics": {
            "train_auc": round(train_auc, 3),
            "bootstrap_unit": "patient_group" if groups is not None else "row",
            "test_auc": round(test_auc, 3),
            "test_auc_95ci": test_auc_ci,
            "brier_train": brier_train,
            "brier_test": brier_test,
            "calibration_intercept": cal_int,
            "calibration_slope": cal_slope,
            "hosmer_lemeshow_chi2": hl_stat,
            "hosmer_lemeshow_p": hl_p,
        },
        "leakage_guard": {
            "imputation_fit_on_train_only": True,
            "scaling_fit_on_train_only": True,
            "lasso_selection_fit_on_train_only": True,
            "patient_level_split_verified": bool(
                groups is not None and "patient_id" in work
                and work.patient_id.astype("string").fillna("").str.strip().ne("").all()
            ),
        },
    }

    return {
        "model_bundle": model_bundle,
        "vifs": vifs,
        "y_test": y_test,
        "p_test": p_test,
        "y_train": y_train,
        "p_train": p_train,
        "dca": dca_df,
        "nomogram_df": pd.DataFrame(nomogram_rows),
    }


def predict_individual_risk(patient_values: Dict[str, Any], model_bundle: Dict[str, Any]) -> Dict[str, Any]:
    """Predict individual probability of life-space restriction using any saved/loaded model bundle."""
    result, _ = _individual_risk(patient_values, model_bundle)
    return result


def _individual_risk(patient_values: dict, model_bundle: dict) -> tuple[dict, float]:
    lp = float(model_bundle["intercept_raw"])
    contributions = {}
    for feat in model_bundle["selected_features"]:
        val = patient_values.get(feat)
        if val is None or (isinstance(val, float) and np.isnan(val)):
            val = float(model_bundle["train_medians"][feat])
        else:
            val = float(val)
        beta = float(model_bundle["coefficients_raw"][feat])
        med = float(model_bundle["train_medians"][feat])
        lp += beta * val
        contributions[feat] = round(beta * (val - med), 4)

    prob = float(1.0 / (1.0 + np.exp(-np.clip(lp, -20.0, 20.0))))
    if prob >= 0.70:
        tier, tier_zh = "High risk (>=70%)", "高风险 (≥70%)"
    elif prob >= 0.40:
        tier, tier_zh = "Moderate risk (40-69%)", "中风险 (40-69%)"
    else:
        tier, tier_zh = "Low risk (<40%)", "低风险 (<40%)"

    return {
        "model_name": model_bundle.get("model_name", "Custom Model"),
        "linear_predictor": round(lp, 4),
        "predicted_probability": round(prob, 4),
        "risk_tier": tier,
        "risk_tier_zh": tier_zh,
        "feature_contributions_vs_median": contributions,
    }, prob


def save_model_bundle(model_bundle: Dict[str, Any], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(model_bundle, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def load_model_bundle(path: str | Path) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def plot_validation_panel(fit_result: Dict[str, Any], out_path: str | Path) -> Path:
    """Render a 4-panel TRIPOD+AI validation figure: ROC, Calibration, DCA, and Nomogram Weight Bar."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    y_test = fit_result["y_test"]
    p_test = fit_result["p_test"]
    m = fit_result["model_bundle"]["validation_metrics"]
    dca = fit_result["dca"]
    nom = fit_result["nomogram_df"].sort_values("max_nomogram_points", ascending=True)

    fig, axes = plt.subplots(2, 2, figsize=(10.5, 8.2), dpi=300, facecolor="white")
    navy = "#1B5E7A"
    slate = "#5C6F7B"
    red = "#C0392B"

    # A: ROC
    fpr, tpr, _ = roc_curve(y_test, p_test)
    ax = axes[0, 0]
    auc_label = f"Validation AUC = {m['test_auc']:.3f}"
    if m["test_auc_95ci"] is not None:
        low, high = m["test_auc_95ci"]
        auc_label += f" (95% CI {low:.3f}-{high:.3f})"
    ax.plot(fpr, tpr, color=navy, lw=2.2, label=auc_label)
    ax.plot([0, 1], [0, 1], ls="--", color=slate, lw=1.0)
    ax.set_xlabel("1 - Specificity (False Positive Rate)", fontsize=9)
    ax.set_ylabel("Sensitivity (True Positive Rate)", fontsize=9)
    ax.set_title("A. Discrimination (ROC Curve)", fontsize=10.5, fontweight="bold", loc="left")
    ax.legend(loc="lower right", fontsize=8, frameon=True)
    ax.grid(alpha=0.25)

    # B: Calibration (decile bins)
    ax = axes[0, 1]
    bins = np.linspace(0, 1, 7)
    bin_ids = np.digitize(p_test, bins) - 1
    mean_p, obs_p = [], []
    for b in range(len(bins) - 1):
        mask = bin_ids == b
        if mask.sum() >= 3:
            mean_p.append(float(np.mean(p_test[mask])))
            obs_p.append(float(np.mean(y_test[mask])))
    ax.plot([0, 1], [0, 1], ls="--", color=slate, lw=1.0, label="Ideal calibration")
    ax.plot(mean_p, obs_p, marker="o", color=navy, lw=2.0, label=f"Model (Brier={m['brier_test']:.3f}, Slope={m['calibration_slope']:.2f})")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel("Predicted Probability", fontsize=9)
    ax.set_ylabel("Observed Proportion", fontsize=9)
    ax.set_title("B. Calibration Curve", fontsize=10.5, fontweight="bold", loc="left")
    ax.legend(loc="upper left", fontsize=8, frameon=True)
    ax.grid(alpha=0.25)

    # C: Decision Curve Analysis
    ax = axes[1, 0]
    ax.plot(dca["threshold"], dca["nb_model"], color=navy, lw=2.2, label="LifeSpace-Stroke Model")
    ax.plot(dca["threshold"], dca["nb_all"], color=red, ls=":", lw=1.4, label="Intervene All")
    ax.plot(dca["threshold"], dca["nb_none"], color=slate, ls="--", lw=1.2, label="Intervene None")
    ax.set_ylim(-0.05, max(0.75, float(dca["nb_model"].max()) + 0.08))
    ax.set_xlabel("Risk Threshold Probability", fontsize=9)
    ax.set_ylabel("Net Benefit", fontsize=9)
    ax.set_title("C. Decision Curve Analysis (DCA)", fontsize=10.5, fontweight="bold", loc="left")
    ax.legend(loc="upper right", fontsize=8, frameon=True)
    ax.grid(alpha=0.25)

    # D: Nomogram Relative Point Contributions
    ax = axes[1, 1]
    colors = [red if b > 0 else navy for b in nom["beta_raw"]]
    ax.barh(nom["feature"], nom["max_nomogram_points"], color=colors, alpha=0.85, height=0.62)
    for idx, (_, r) in enumerate(nom.iterrows()):
        sign = "+" if r["beta_raw"] > 0 else "-"
        ax.text(r["max_nomogram_points"] + 1.5, idx, f"{r['max_nomogram_points']:.0f} pts (OR={r['odds_ratio']:.2f}, {sign})",
                va="center", fontsize=7.8, color="#1E2D38")
    ax.set_xlim(0, 155)
    ax.set_xlabel("Maximum Nomogram Point Span (0-100 Scale)", fontsize=9)
    ax.set_title("D. Selected Predictors & Nomogram Point Spans", fontsize=10.5, fontweight="bold", loc="left")
    ax.grid(axis="x", alpha=0.25)

    fig.tight_layout()
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


DEFAULT_PREDICTORS = (
    "age", "sex_male", "education_code", "housing_stairs", "residence_rural",
    "monthly_income", "assistive_device", "stroke_hemorrhagic", "stroke_duration_months",
    "nihss", "comorbidity_count", "fall_history_1yr", "bmi",
    "bi", "tug", "mmse", "gds15", "mfes", "ssrs",
)


def _binary_outcomes(df: pd.DataFrame, outcome_col: str) -> tuple[pd.DataFrame, np.ndarray]:
    work = df.dropna(subset=[outcome_col])
    y = pd.to_numeric(work[outcome_col]).to_numpy(dtype=float)
    if not np.isin(y, (0, 1)).all() or np.unique(y).size != 2:
        raise ValueError("Outcome must be binary and contain both events (1) and non-events (0).")
    return work, y.astype(int)


def _calibration_fit(y: np.ndarray, lp: np.ndarray) -> tuple[float | None, float | None]:
    if np.ptp(lp) <= 1e-12:
        return None, None
    # Center/scale the optimizer inputs, preserving the C=1e6 penalty on the raw slope.
    center, scale = float(lp.mean()), float(lp.std())
    lr = LogisticRegression(max_iter=2000, tol=1e-10, **_lr_reg(1e6 * scale**2))
    lr.fit(((lp - center) / scale).reshape(-1, 1), y)
    slope = float(lr.coef_[0, 0]) / scale
    return float(lr.intercept_[0]) - slope * center, slope


def _citl(y: np.ndarray, lp: np.ndarray) -> float:
    """Fit the calibration intercept with logit slope fixed at one."""
    return float(brentq(lambda a: float(np.sum(expit(a + lp) - y)),
                        -float(lp.max()) - 50, -float(lp.min()) + 50))


def _recalibration_metrics(y: np.ndarray, lp: np.ndarray) -> Dict[str, Any]:
    p = expit(lp)
    intercept, slope = _calibration_fit(y, lp)
    hl_stat, hl_p = _hosmer_lemeshow(y, p)
    return {
        "auc": float(roc_auc_score(y, p)),
        "brier": float(brier_score_loss(y, p)),
        "calibration_intercept": intercept,
        "calibration_slope": slope,
        "hosmer_lemeshow_chi2": hl_stat,
        "hosmer_lemeshow_p": hl_p,
        "citl": _citl(y, lp),
        "eo_ratio": float(p.sum() / y.sum()),
        "mean_predicted_risk": float(p.mean()),
        "observed_prevalence": float(y.mean()),
    }


def recalibrate_model_bundle(
    model_bundle: Dict[str, Any],
    external_df: pd.DataFrame,
    outcome_col: str = "lsa_restricted",
    method: str = "logistic_recalibration",
    validation_df: pd.DataFrame | None = None,
) -> Dict[str, Any]:
    """Fit the update cohort and optionally evaluate on a separate held-out cohort."""
    if method not in {"intercept_only", "logistic_recalibration"}:
        raise ValueError("Unknown recalibration method.")
    work, y = _binary_outcomes(external_df, outcome_col)
    features = list(model_bundle["selected_features"])
    if validation_df is not None:
        def identifiers(frame, key):
            return {str(v).strip() for v in frame[key].dropna() if str(v).strip()}

        def row_hashes(frame):
            # Fixed column order, numeric types, signed zero and null representation.
            values = frame.reindex(columns=[*features, outcome_col]).astype("float64")
            values = values.mask(values == 0, 0.0).mask(values.isna(), np.nan)
            return set(pd.util.hash_pandas_object(values, index=False))

        shared_id = any(
            identifiers(external_df, key) & identifiers(validation_df, key)
            for key in ("study_id", "patient_id") if key in external_df and key in validation_df
        )
        if shared_id or row_hashes(external_df) & row_hashes(validation_df):
            raise ValueError("validation_df overlaps with external_df; provide strictly disjoint held-out records")
    medians = {f: float(model_bundle["train_medians"][f]) for f in features}
    def logits(cohort: pd.DataFrame, bundle: dict) -> np.ndarray:
        X = cohort.reindex(columns=features).astype(float).fillna(medians).to_numpy()
        coefs = np.array([bundle["coefficients_raw"][f] for f in features], dtype=float)
        lp = float(bundle["intercept_raw"]) + X @ coefs
        if not np.isfinite(lp).all():
            raise ValueError("External predictors and the model must produce finite logits.")
        return lp

    def measure(y: np.ndarray, lp: np.ndarray, scope: str) -> dict:
        return {
            **_recalibration_metrics(y, lp), "evaluation_scope": scope,
            "n_samples": len(y), "n_events": int(y.sum()),
        }

    lp = logits(work, model_bundle)
    scope = "apparent_in_sample_on_update_set"
    before = measure(y, lp, scope)

    if method == "intercept_only":
        alpha = before["citl"]
        beta = 1.0
    else:
        alpha, beta = before["calibration_intercept"], before["calibration_slope"]
        if beta is None or beta <= 0:
            raise ValueError("Logistic recalibration requires a strictly positive identifiable slope.")

    updated = deepcopy(model_bundle)
    updated["intercept_raw"] = round(alpha + beta * float(model_bundle["intercept_raw"]), 6)
    updated["coefficients_raw"] = {
        f: round(beta * float(coef), 6) for f, coef in model_bundle["coefficients_raw"].items()
    }
    updated["model_name"] = model_bundle.get("model_name", "Custom Model") + " (Recalibrated)"
    for row in updated.get("nomogram_table", []):
        coefficient = updated["coefficients_raw"][row["feature"]]
        row["beta_raw"] = round(coefficient, 4)
        row["odds_ratio"] = round(math.exp(coefficient), 3)
    after = measure(y, logits(work, updated), scope)
    params = {"method": method, "alpha_intercept": alpha, "beta_slope": beta}
    metrics = {"before_metrics": before, "after_metrics": after,
               "apparent_before_metrics": before, "apparent_after_metrics": after}
    if validation_df is not None:
        validation, y_validation = _binary_outcomes(validation_df, outcome_col)
        scope = "heldout_evaluation_set"
        metrics["heldout_before_metrics"] = measure(y_validation, logits(validation, model_bundle), scope)
        metrics["heldout_after_metrics"] = measure(y_validation, logits(validation, updated), scope)
    updated["recalibration_metadata"] = {
        **params, "n_external": len(y), "events_external": int(y.sum()), **metrics,
    }
    return {**metrics, "recalibration_params": params, "updated_bundle": updated}


def _benchmark_estimators(random_state: int) -> dict:
    def pipeline(estimator: Any) -> Pipeline:
        return Pipeline([
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("scaler", StandardScaler()),
            ("model", estimator),
        ])

    logistic = LogisticRegression(solver=_l1_solver(), max_iter=3000, random_state=random_state)
    lr_params = signature(LogisticRegression).parameters
    penalty = lr_params.get("penalty")
    regularization = (
        {"model__l1_ratio": [0.0, 1.0]} if penalty is None or penalty.default == "deprecated"
        else {"model__penalty": ["l2", "l1"]}
    )
    c_grid = [0.03, 0.1, 0.3, 1.0, 3.0]
    strength_grid = (
        {"model__alpha": [1.0 / c for c in c_grid]} if "alpha" in lr_params
        else {"model__C": c_grid}
    )
    return {
        "baseline_logistic": (pipeline(LogisticRegression(max_iter=2000)), {}),
        "penalized_logistic": (pipeline(logistic), {**strength_grid, **regularization}),
        "random_forest": (
            pipeline(RandomForestClassifier(n_estimators=120, random_state=random_state)),
            {"model__max_depth": [4, 7], "model__min_samples_leaf": [5, 10]},
        ),
        "gradient_boosting": (
            pipeline(GradientBoostingClassifier(n_estimators=80, random_state=random_state)),
            {"model__max_depth": [2, 3], "model__learning_rate": [0.05, 0.1]},
        ),
    }


def _percentile_interval(values: np.ndarray) -> list[float]:
    return np.quantile(values, [0.025, 0.975]).tolist()


def benchmark_prediction_models(
    df: pd.DataFrame,
    outcome_col: str = "lsa_restricted",
    predictors: Sequence[str] = DEFAULT_PREDICTORS,
    baseline_predictors: Sequence[str] = ("age", "sex_male", "nihss"),
    outer_splits: int = 5,
    inner_splits: int = 3,
    n_bootstrap: int = 100,
    random_state: int = 42,
) -> Dict[str, Any]:
    """Compare paired out-of-fold risks with independent preprocessing in every CV fit."""
    for value, label, minimum in (
        (outer_splits, "outer_splits", 2), (inner_splits, "inner_splits", 2),
        (n_bootstrap, "n_bootstrap", 1),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < minimum:
            raise ValueError(f"{label} must be an integer of at least {minimum}.")

    work, y = _binary_outcomes(df, outcome_col)
    groups = _patient_groups(work)
    if groups is not None and len(np.unique(groups)) < len(groups):
        raise ValueError("Nested stratified benchmarking requires one row per patient.")
    features = list(predictors)
    baseline = list(baseline_predictors)
    _check_predictors(features + baseline, outcome_col)
    if not features or not baseline:
        raise ValueError("Specify clinical predictors independently of the outcome and LSA total.")
    X_full = work[features].astype(float)
    X_baseline = work[baseline].astype(float)
    minority = int(np.bincount(y).min())
    if minority < outer_splits or minority - math.ceil(minority / outer_splits) < inner_splits:
        raise ValueError("Insufficient events or non-events for the requested nested stratified folds.")

    outer = StratifiedKFold(n_splits=outer_splits, shuffle=True, random_state=random_state)
    inner = StratifiedKFold(n_splits=inner_splits, shuffle=True, random_state=random_state)
    estimators = _benchmark_estimators(random_state)
    oof = {name: np.empty(len(y)) for name in estimators}
    for train, test in outer.split(X_full, y):
        for name, (pipeline, grid) in estimators.items():
            X = X_baseline if name == "baseline_logistic" else X_full
            # Searching the whole pipeline fits imputation and scaling again on
            # each inner-training fold, then refits on the full outer-training fold.
            estimator = GridSearchCV(
                pipeline, grid, cv=inner, scoring="roc_auc", error_score="raise",
            ) if grid else pipeline
            estimator.fit(X.iloc[train], y[train])
            oof[name][test] = estimator.predict_proba(X.iloc[test])[:, 1]

    rng = np.random.default_rng(random_state)
    event, nonevent = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    bootstrap_aucs = {name: np.empty(n_bootstrap) for name in estimators}
    for draw in range(n_bootstrap):
        index = np.concatenate((rng.choice(event, size=len(event)), rng.choice(nonevent, size=len(nonevent))))
        for name, p in oof.items():
            bootstrap_aucs[name][draw] = roc_auc_score(y[index], p[index])

    base = oof["baseline_logistic"]
    base_auc = float(roc_auc_score(y, base))
    models = []
    for name, p in oof.items():
        auc = float(roc_auc_score(y, p))
        intercept, slope = _calibration_fit(y, logit(np.clip(p, 1e-12, 1.0 - 1e-12)))
        treated = p >= 0.40
        net_benefit = (treated[event].sum() - (0.40 / 0.60) * treated[nonevent].sum()) / len(y)
        result = {
            "model": name, "oof_prob": p.tolist(), "oof_auc": auc,
            "oof_auc_95ci": _percentile_interval(bootstrap_aucs[name]),
            "brier": float(brier_score_loss(y, p)), "calibration_intercept": intercept,
            "calibration_slope": slope, "net_benefit_at_40pct": float(net_benefit),
        }
        if name == "penalized_logistic":
            result["display_name"] = "Penalized Logistic (L1/L2)"
        if name != "baseline_logistic":
            delta = auc - base_auc
            draws = bootstrap_aucs[name] - bootstrap_aucs["baseline_logistic"]
            # Approximate a paired two-sided null test using centered draws.
            p_value = (1 + np.count_nonzero(np.abs(draws - delta) >= abs(delta))) / (n_bootstrap + 1)
            change = p - base
            nri_event = float(np.sign(change[event]).mean())
            nri_nonevent = float(-np.sign(change[nonevent]).mean())
            result.update(
                delta_auc=delta, delta_auc_95ci=_percentile_interval(draws), delta_auc_p=float(p_value),
                continuous_nri=nri_event + nri_nonevent, nri_events=nri_event,
                nri_nonevents=nri_nonevent, idi=float(change[event].mean() - change[nonevent].mean()),
            )
        models.append(result)

    recommended = max(models, key=lambda model: (model["oof_auc"], -model["brier"]))
    return {
        "n_samples": len(y), "n_events": int(y.sum()), "outer_splits": int(outer_splits),
        "inner_splits": int(inner_splits), "baseline_model": "baseline_logistic", "models": models,
        "recommended_model": recommended["model"],
        "bootstrap_scope": "fixed_oof_predictions",
        "selection_bias_note": (
            "Ranking and scoring the winner on the same OOF predictions can yield an optimistic estimate "
            "for the selected model. The bootstrap holds fitted predictions fixed and omits refitting and "
            "model-selection uncertainty."
        ),
        "summary_note": (
            "Recommendation ranks paired out-of-fold AUC, with Brier score breaking ties. "
            "Paired stratified bootstrap intervals and p-values condition on the fitted OOF predictions."
        ),
    }


_MODIFIABLE_BOUNDS = {
    "bi": (0.0, 100.0), "tug": (6.0, 60.0), "mmse": (0.0, 30.0), "gds15": (0.0, 15.0),
    "mfes": (0.0, 10.0), "ssrs": (12.0, 66.0),
    "assistive_device": (0.0, 1.0), "housing_stairs": (0.0, 1.0),
}


def evaluate_input_scenarios(
    patient_features: Dict[str, Any],
    model_bundle: Dict[str, Any],
    custom_modifications: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Compare modeled risks after bounded changes to clinical inputs.

    The deprecated simulate_rehab_interventions alias is retained for compatibility.
    """
    baseline, raw_p_base = _individual_risk(patient_features, model_bundle)
    p_base = baseline["predicted_probability"]
    medians = model_bundle["train_medians"]
    current = {}
    for feature in _MODIFIABLE_BOUNDS:
        value = patient_features.get(feature)
        if value is None or pd.isna(value):
            value = medians.get(feature)
        if value is not None:
            current[feature] = float(value)
            if not math.isfinite(current[feature]):
                raise ValueError(f"{feature} must be finite.")

    def evaluate(name: str, targets: Dict[str, float], components: list[str]) -> Dict[str, Any]:
        changes = {}
        values = dict(patient_features)
        for feature, value in targets.items():
            low, high = _MODIFIABLE_BOUNDS[feature]
            target = float(value)
            if not math.isfinite(target):
                raise ValueError(f"{feature} modification must be finite.")
            target = min(high, max(low, target))
            if current.get(feature) != target:
                values[feature] = target
                changes[feature] = {"from": current.get(feature), "to": target}
        risk, raw_probability = _individual_risk(values, model_bundle)
        probability = risk["predicted_probability"]
        delta = raw_probability - raw_p_base
        arr = round(-delta, 10) or 0.0
        return {
            "scenario": name, "baseline_probability": p_base, "simulated_probability": probability,
            "arr": arr, "arr_pct_points": 100.0 * arr,
            "rrr_pct": (-100.0 * delta / raw_p_base) or 0.0,
            "delta_modeled_risk": round(delta, 6) or 0.0,
            "delta_modeled_risk_pp": round(delta * 100.0, 2) or 0.0,
            "risk_reduction_pp": round(-delta * 100.0, 2) or 0.0,
            "scenario_components": components,
            "simulated_risk_tier": risk["risk_tier"], "simulated_risk_tier_zh": risk["risk_tier_zh"],
            "applied_changes": changes,
        }

    specifications = {
        "tug_minus_3s": ("tug", lambda v: v - 3.0),
        "bi_plus_10": ("bi", lambda v: v + 10.0),
        "mfes_plus_2": ("mfes", lambda v: v + 2.0),
        "gds15_to_3": ("gds15", lambda v: 3.0),
        "ssrs_plus_10": ("ssrs", lambda v: v + 10.0),
    }
    targets = {
        feature: change(current[feature]) for feature, change in specifications.values() if feature in current
    }
    individual = []
    for name, (feature, _) in specifications.items():
        item = evaluate(name, {feature: targets[feature]} if feature in targets else {}, [name])
        selected = feature in model_bundle["selected_features"]
        item.update(selected_in_model=selected, display_note="" if selected else "(not selected)")
        individual.append(item)
    custom = None
    locked = []
    if custom_modifications is not None:
        locked = sorted(set(custom_modifications) - _MODIFIABLE_BOUNDS.keys())
        allowed = {f: value for f, value in custom_modifications.items() if f in _MODIFIABLE_BOUNDS}
        custom = evaluate("custom_scenario", allowed, list(allowed))
    combined = evaluate("combined_tug_bi_mfes_gds_ssrs", targets, list(specifications))
    return {
        "baseline_probability": p_base, "baseline_risk": baseline,
        "scenarios": individual + [combined],
        "custom_scenario": custom, "locked_ignored": locked,
        "ranked_modifiable_levers": sorted(individual, key=lambda scenario: scenario["risk_reduction_pp"], reverse=True),
        "interpretation": (
            "Model-input sensitivity analysis only; describes changes in modeled probability under altered "
            "inputs and does not estimate causal treatment effects."
        ),
    }


simulate_rehab_interventions = evaluate_input_scenarios


def _fit_demo_model() -> Dict[str, Any]:
    from .synthetic_cohort import generate_demo_cohort

    return fit_and_validate_model(
        generate_demo_cohort(n=450, seed=2026), "lsa_restricted", DEFAULT_PREDICTORS,
        split_mode="temporal", n_bootstrap=50,
        model_name="Synthetic Benchmark Demo Model (Replace with Hospital Cohort)",
    )["model_bundle"]

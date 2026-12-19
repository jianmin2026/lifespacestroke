#!/usr/bin/env python3
"""Reproduce all figures, synthetic demonstration metrics, and artifacts for the manuscript."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
import numpy as np
from scipy.special import expit
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lifespacestroke import (
    __version__ as bundle_version,
    score_patient_record,
    build_webber_profile,
    render_clinical_report_html,
    generate_demo_cohort,
    build_univariate_table,
    fit_and_validate_model,
    predict_individual_risk,
    save_model_bundle,
    plot_patient_conical_profile,
    benchmark_prediction_models,
    recalibrate_model_bundle,
    evaluate_input_scenarios,
)
from lifespacestroke.cli import DEFAULT_PREDICTORS


def draw_architecture_figure(out_path: Path):
    """Figure 1: Clean component, data-flow, and trust-boundary architecture."""
    fig, ax = plt.subplots(figsize=(10.2, 4.7), dpi=300, facecolor="white")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 52)
    ax.axis("off")

    def box(x, y, w, h, title, body, fc="#F5F8FA", ec="#1B5E7A", title_c="#0F2942"):
        p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.6,rounding_size=1.3", facecolor=fc, edgecolor=ec, linewidth=1.35)
        ax.add_patch(p)
        ax.text(x + w / 2, y + h - 2.0, title, ha="center", va="top", fontsize=8.8, fontweight="bold", color=title_c)
        ax.text(x + w / 2, y + h - 5.6, body, ha="center", va="top", fontsize=7.6, color="#233747", linespacing=1.42)

    def arrow(x1, y1, x2, y2, label="", dx=0.0, dy=1.1, ha="center"):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color="#4A606D", lw=1.45))
        if label:
            ax.text((x1 + x2) / 2 + dx, (y1 + y2) / 2 + dy, label, ha=ha, va="center", fontsize=6.6, color="#4A606D", style="italic")

    ax.text(50, 50.4, "lifespacestroke v1.0.2 — Software Components, Data Flow, and Local Trust Boundary",
            ha="center", va="top", fontsize=10.6, fontweight="bold", color="#0F2942")

    # Dashed local-host trust boundary
    trust = FancyBboxPatch((0.8, 1.8), 98.4, 45.6, boxstyle="round,pad=0.4,rounding_size=1.5",
                           facecolor="none", edgecolor="#7B8E9C", linewidth=1.1, linestyle="--")
    ax.add_patch(trust)
    ax.text(2.4, 46.2, "Local-Host Trust Boundary (127.0.0.1 loopback default; no external network calls)",
            ha="left", va="top", fontsize=7.2, color="#526675", fontweight="bold")

    box(2.5, 26.5, 27.2, 16.5, "1. Tablet Web Interface",
        "Four-step browser UI (manifest)\nTUG timer & scale checklists\nLSA-C rings & scenario sliders\nLongitudinal trajectory view",
        fc="#EBF5F8", ec="#0D5C75")

    box(36.4, 26.5, 27.2, 16.5, "2. Scoring & Profile Core",
        "Seven clinical scale scorers\nRange & boundary QC guards\nWebber-inspired heuristic profile\nPrintable follow-up report",
        fc="#FDF4F3", ec="#B84A39", title_c="#7F2417")

    box(70.3, 26.5, 27.2, 16.5, "3. Local SQLite Repository",
        "Pseudonymous study IDs\nIdentifier screening & RBAC\nField-level AES-256-GCM\nSHA-256 hash-chained log",
        fc="#F6F3FA", ec="#5C4B8A", title_c="#3B2E63")

    box(2.5, 4.2, 58.0, 16.5, "4. Research Analytics & CLI (lifespacestroke)",
        "Patient-grouped date-ordered / stratified splits · Nested 5×3 CV benchmark\n"
        "Logistic / intercept-only recalibration (apparent & held-out evaluation)\n"
        "Model-input scenario calculator (non-causal) · Portable JSON model bundles",
        fc="#EEF7F1", ec="#1D7044", title_c="#144D2F")

    box(66.0, 4.2, 31.5, 16.5, "5. Export & Verification",
        "Pseudonymized CSV cohort export\nAudit-chain verifier (CLI/API)\nAutomated test suite & CI\nSynthetic demo container",
        fc="#FFF9EC", ec="#B45309", title_c="#7C3806")

    arrow(30.3, 34.7, 35.8, 34.7, "JSON", dy=1.6)
    arrow(64.2, 34.7, 69.7, 34.7, "Screened", dy=1.6)
    arrow(50.0, 25.9, 50.0, 21.3)
    arrow(83.5, 25.9, 83.5, 21.3)
    arrow(65.4, 12.4, 61.1, 12.4, "CSV", dy=1.6)
    arrow(16.5, 21.3, 16.5, 25.9, "Model JSON", dx=1.4, dy=0.0, ha="left")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def draw_advanced_validation_panel(
    bench: dict,
    recal: dict,
    heldout_df,
    orig_bundle: dict,
    temporal_fit: dict,
    sim: dict,
    out_path: Path,
):
    """Figure 3: 4-Panel Synthetic Demonstration of Nested CV, Held-Out Recalibration, DCA, and Input Scenarios."""
    fig, axes = plt.subplots(2, 2, figsize=(11.4, 8.8), dpi=300, facecolor="white")
    navy = "#0F2942"
    teal = "#0D5C75"
    green = "#15803D"
    red = "#C0392B"
    slate = "#64748B"

    # Panel A: 5x3 Nested CV 4-Model Benchmark (Synthetic)
    ax = axes[0, 0]
    labels_map = {
        "baseline_logistic": "Baseline Only\n(Age+Sex+NIHSS)",
        "gradient_boosting": "Gradient\nBoosting",
        "random_forest": "Random\nForest",
        "penalized_logistic": "Penalized Logistic\n(L1/L2 Grid)",
    }
    ordered = sorted(bench["models"], key=lambda m: m["oof_auc"])
    y_pos = np.arange(len(ordered))
    aucs = [m["oof_auc"] for m in ordered]
    err_lo = [m["oof_auc"] - m["oof_auc_95ci"][0] for m in ordered]
    err_hi = [m["oof_auc_95ci"][1] - m["oof_auc"] for m in ordered]
    colors = [teal if m["model"] == "penalized_logistic" else (slate if m["model"] == "baseline_logistic" else "#5D8EA2") for m in ordered]
    ax.barh(y_pos, aucs, xerr=[err_lo, err_hi], height=0.56, color=colors, alpha=0.9, capsize=3.5, ecolor=navy)
    ax.set_yticks(y_pos)
    ax.set_yticklabels([labels_map.get(m["model"], m["model"]) for m in ordered], fontsize=8.3)
    ax.set_xlim(0.55, 1.15)
    ax.set_xticks([0.6, 0.7, 0.8, 0.9, 1.0])
    for idx, m in enumerate(ordered):
        txt = f"{m['oof_auc']:.3f}"
        if "delta_auc" in m:
            txt += f" (+{m['delta_auc']:.3f}, NRI={m['continuous_nri']:.2f})"
        ax.text(m["oof_auc_95ci"][1] + 0.008, idx, txt, va="center", fontsize=7.6, color=navy,
                fontweight="bold" if m["model"] == "penalized_logistic" else "normal")
    ax.set_xlabel("Out-of-Fold ROC AUC (5×3 Nested CV, Fixed-OOF 95% CI)", fontsize=8.4)
    ax.set_title("A. Nested CV Benchmark (Synthetic N = 450)", fontsize=10.0, fontweight="bold", loc="left", color=navy)
    ax.grid(axis="x", alpha=0.25)

    # Panel B: Held-Out Recalibration on Second Synthetic Cohort (fit n=225, evaluated n=225)
    ax = axes[0, 1]
    feats = list(orig_bundle["selected_features"])
    medians = {f: float(orig_bundle["train_medians"][f]) for f in feats}
    X_eval = heldout_df.reindex(columns=feats).astype(float).fillna(medians).to_numpy()
    y_eval = heldout_df["lsa_restricted"].astype(int).to_numpy()
    p_before = expit(orig_bundle["intercept_raw"] + X_eval @ np.array([orig_bundle["coefficients_raw"][f] for f in feats]))
    upd = recal["updated_bundle"]
    p_after = expit(upd["intercept_raw"] + X_eval @ np.array([upd["coefficients_raw"][f] for f in feats]))

    def cal_points(y, p, n_bins=6):
        qs = np.quantile(p, np.linspace(0, 1, n_bins + 1))
        qs[0] -= 1e-6
        qs[-1] += 1e-6
        mx, my = [], []
        for lo, hi in zip(qs[:-1], qs[1:]):
            mask = (p > lo) & (p <= hi)
            if mask.sum() >= 5:
                mx.append(float(p[mask].mean()))
                my.append(float(y[mask].mean()))
        return mx, my

    bx, by = cal_points(y_eval, p_before)
    ax_p, ay_p = cal_points(y_eval, p_after)
    bm, am = recal["heldout_before_metrics"], recal["heldout_after_metrics"]
    ax.plot([0, 1], [0, 1], ls="--", color=slate, lw=1.1, label="Ideal calibration")
    ax.plot(bx, by, marker="s", color=red, lw=1.9,
            label=f"Before update (Brier={bm['brier']:.3f}, slope={bm['calibration_slope']:.2f})")
    ax.plot(ax_p, ay_p, marker="o", color=green, lw=2.2,
            label=f"After update (Brier={am['brier']:.3f}, slope={am['calibration_slope']:.2f})")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel("Predicted Probability (Held-Out Shifted Synthetic Subset)", fontsize=8.4)
    ax.set_ylabel("Observed Proportion", fontsize=8.4)
    ax.set_title(f"B. Held-Out Logistic Recalibration (Synthetic n = {len(y_eval)})", fontsize=10.0, fontweight="bold", loc="left", color=navy)
    ax.legend(loc="upper left", fontsize=7.5, frameon=True)
    ax.grid(alpha=0.25)

    # Panel C: Decision Curve Analysis (Date-Ordered Synthetic Holdout)
    ax = axes[1, 0]
    dca = temporal_fit["dca"]
    ax.plot(dca["threshold"], dca["nb_model"], color=teal, lw=2.2, label="Train-Only L1-Logistic Model")
    ax.plot(dca["threshold"], dca["nb_all"], color=red, ls=":", lw=1.5, label="Treat All")
    ax.plot(dca["threshold"], dca["nb_none"], color=slate, ls="--", lw=1.2, label="Treat None")
    ax.set_ylim(-0.05, max(0.76, float(dca["nb_model"].max()) + 0.08))
    ax.set_xlabel("Risk Threshold Probability", fontsize=8.4)
    ax.set_ylabel("Net Benefit", fontsize=8.4)
    ax.set_title("C. Decision Curve (Date-Ordered Synthetic Holdout, n = 135)", fontsize=10.0, fontweight="bold", loc="left", color=navy)
    ax.legend(loc="upper right", fontsize=7.9, frameon=True)
    ax.grid(alpha=0.25)

    # Panel D: Model-Input Scenario Analysis (Non-Causal, Single & Combined Inputs)
    ax = axes[1, 1]
    sc_names = {
        "tug_minus_3s": "Single: TUG −3 s",
        "bi_plus_10": "Single: BI +10",
        "ssrs_plus_10": "Single: SSRS +10",
        "mfes_plus_2": "Single: MFES +2.0",
        "gds15_to_3": "Single: GDS-15 → 3",
        "combined_tug_bi_mfes_gds_ssrs": "Combined:\nTUG, BI, MFES, GDS, SSRS",
    }
    ordered_sc = list(reversed(sim["ranked_modifiable_levers"])) + [
        next(s for s in sim["scenarios"] if s["scenario"] == "combined_tug_bi_mfes_gds_ssrs")
    ]
    sy = np.arange(len(ordered_sc))
    drops = [max(0.0, s["risk_reduction_pp"]) for s in ordered_sc]
    sc_cols = [green if s["scenario"] == "combined_tug_bi_mfes_gds_ssrs" else teal for s in ordered_sc]
    ax.barh(sy, drops, height=0.56, color=sc_cols, alpha=0.88)
    ax.set_yticks(sy)
    ax.set_yticklabels([sc_names[s["scenario"]] for s in ordered_sc], fontsize=8.0)
    max_d = max(drops) if drops else 10.0
    ax.set_xlim(0, max(24.0, max_d * 1.85))
    for idx, s in enumerate(ordered_sc):
        dp = s["delta_modeled_risk_pp"]
        if s.get("selected_in_model") is False:
            lbl = f"Δ 0.0 pp {s['display_note']}"
        else:
            lbl = f"Δ {dp:+.1f} pp (→{s['simulated_probability']*100:.1f}%)"
        ax.text(max(0.0, s["risk_reduction_pp"]) + 0.55, idx, lbl,
                va="center", fontsize=7.5, color=navy,
                fontweight="bold" if s["scenario"] == "combined_tug_bi_mfes_gds_ssrs" else "normal")
    ax.set_xlabel("Decrease in Modeled Probability (pp, non-causal)", fontsize=8.4)
    ax.set_title(f"D. Model-Input Scenario Analysis (CASE-72M, Base {sim['baseline_probability']*100:.1f}%)", fontsize=10.0, fontweight="bold", loc="left", color=navy)
    ax.grid(axis="x", alpha=0.25)

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def draw_graphical_abstract(out_path: Path, bench_penalized: dict, recal: dict):
    """Restrained, honest Route-A Graphical Abstract (Synthetic Software Demonstration)."""
    fig, ax = plt.subplots(figsize=(10.2, 4.1), dpi=300, facecolor="white")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 42)
    ax.axis("off")

    ax.text(50, 40.0, "lifespacestroke: Python Toolkit for Post-Stroke Life-Space Assessment & Prediction Modeling",
            ha="center", va="top", fontsize=10.3, fontweight="bold", color="#0F2942")

    hb, ha = recal["heldout_before_metrics"], recal["heldout_after_metrics"]
    steps = [
        (2.0, "#EBF5F8", "#0D5C75", "1. Tablet Follow-Up\nInterface (PWA)", "7 implemented scales\nTUG timer & GDS-15\nLSA-C 5-ring scoring\nHeuristic profile sheet"),
        (26.8, "#F6F3FA", "#5C4B8A", "2. Local SQLite\nLongitudinal Store", "Pseudonymous IDs\nIdentifier screening\nField AES-256-GCM\nRBAC & hash-chain log"),
        (51.6, "#EEF7F1", "#1D7044", "3. Research CLI\n(Synthetic Demo)", f"5×3 Nested CV (4 models)\nOOF AUC {bench_penalized['oof_auc']:.3f} (+{bench_penalized['delta_auc']:.3f})\nHeld-out recalibration:\nBrier {hb['brier']:.3f}→{ha['brier']:.3f}"),
        (76.4, "#FDF4F3", "#B84A39", "4. Input Scenario\nCalculator", "Non-causal sensitivity\nSingle & combined inputs\nLocked demographics\nPortable JSON bundles"),
    ]
    for x, fc, ec, title, txt in steps:
        p = FancyBboxPatch((x, 6.2), 21.4, 27.5, boxstyle="round,pad=0.6,rounding_size=1.4", facecolor=fc, edgecolor=ec, linewidth=1.4)
        ax.add_patch(p)
        ax.text(x + 10.7, 32.0, title, ha="center", va="top", fontsize=8.4, fontweight="bold", color=ec, linespacing=1.18)
        ax.text(x + 10.7, 23.2, txt, ha="center", va="top", fontsize=7.5, color="#1E2D38", linespacing=1.42)

    for x1, x2 in [(24.1, 26.2), (48.9, 51.0), (73.7, 75.8)]:
        ax.annotate("", xy=(x2, 20.0), xytext=(x1, 20.0), arrowprops=dict(arrowstyle="-|>", color="#455D6D", lw=1.7))

    ax.text(50, 2.2, "Open-source Python package (MIT) · Synthetic examples illustrate software functionality, not clinical efficacy",
            ha="center", va="center", fontsize=8.0, color="#4A606D", style="italic")
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", "--out-dir", type=Path, default=ROOT / "reproduced_outputs")
    outdir = parser.parse_args(argv).outdir
    outdir.mkdir(parents=True, exist_ok=True)

    draw_architecture_figure(outdir / "Figure1_Architecture.png")

    sample_patient = score_patient_record({
        "patient_id": "CASE-72M", "age": 72, "sex": "male", "education": "primary",
        "housing": "stairs", "residence": "urban", "monthly_income": 2200,
        "assistive_device": True, "fall_history_1yr": True, "nihss": 6,
        "comorbidity_count": 3, "bmi": 24.5, "bi": 75, "tug": 17.5,
        "mmse": 19, "gds15": 7, "mfes": [8.4]*10 + [4.6]*4,
        "ssrs": {"item1": 2, "item2": 3, "item3": 2, "item4": 2, "item5": 7, "item6": ["spouse"], "item7": ["spouse"], "item8": 1, "item9": 1, "item10": 1},
        "lsa_levels": [
            {"level": 1, "reached": True, "frequency": 4, "independence": 1.5},
            {"level": 2, "reached": True, "frequency": 3, "independence": 1.5},
            {"level": 3, "reached": True, "frequency": 2, "independence": 1.0},
            {"level": 4, "reached": False},
            {"level": 5, "reached": False},
        ],
    })
    prof = build_webber_profile(sample_patient)
    plot_patient_conical_profile(prof, outdir / "Figure2_Clinical_Profile.png")

    df = generate_demo_cohort(n=450, seed=2026)
    uni = build_univariate_table(df, "lsa_restricted", DEFAULT_PREDICTORS)
    uni.to_csv(outdir / "demo_univariate_table.csv", index=False)

    fit = fit_and_validate_model(df, "lsa_restricted", DEFAULT_PREDICTORS, split_mode="temporal", n_bootstrap=200, random_state=42)
    bundle = fit["model_bundle"]
    save_model_bundle(bundle, outdir / "demo_model_bundle.json")

    bench = benchmark_prediction_models(df, "lsa_restricted", DEFAULT_PREDICTORS, outer_splits=5, inner_splits=3, n_bootstrap=500, random_state=42)
    ext_df = generate_demo_cohort(n=450, seed=2027)
    ext_df["lsa_total"] = (ext_df["lsa_total"] + 12.0).clip(0.0, 120.0)
    ext_df["lsa_restricted"] = (ext_df["lsa_total"] <= 60.0).astype(int)
    update_df, heldout_df = ext_df.iloc[:225], ext_df.iloc[225:]
    recal_log = recalibrate_model_bundle(bundle, update_df, validation_df=heldout_df)
    recal_int = recalibrate_model_bundle(bundle, update_df, method="intercept_only", validation_df=heldout_df)

    case_features = {
        "age": 72, "sex_male": 1, "education_code": 1, "housing_stairs": 1, "residence_rural": 0,
        "monthly_income": 2200, "assistive_device": 1, "stroke_hemorrhagic": 0, "stroke_duration_months": 18,
        "nihss": 6, "comorbidity_count": 3, "fall_history_1yr": 1, "bmi": 24.5,
        "bi": 75, "tug": 17.5, "mmse": 19, "gds15": 7, "mfes": sample_patient["mfes_mean"], "ssrs": sample_patient["ssrs_total"],
    }
    risk = predict_individual_risk(case_features, bundle)
    sim = evaluate_input_scenarios(case_features, bundle, {"tug": 14.5, "bi": 85.0, "mfes": 9.0, "gds15": 3.0, "ssrs": 31.0})

    draw_advanced_validation_panel(bench, recal_log, heldout_df, bundle, fit, sim, outdir / "Figure3_Validation_Panel.png")
    bench_penalized = next(m for m in bench["models"] if m["model"] == "penalized_logistic")
    draw_graphical_abstract(outdir / "Graphical_Abstract.png", bench_penalized, recal_log)

    html_report = render_clinical_report_html(prof, risk_prediction=risk, lang="zh")
    (outdir / "Example_Nursing_Followup_Report_ZH.html").write_text(html_report, encoding="utf-8")

    summary = {
        "package": bundle_version,
        "cohort_n": len(df),
        "cohort_restricted_n": int(df["lsa_restricted"].sum()),
        "cohort_restricted_pct": round(float(df["lsa_restricted"].mean() * 100), 2),
        "sample_patient": {
            "lsa_total": sample_patient["lsa_total"],
            "lsa_m": sample_patient["lsa_m"],
            "lsa_e": sample_patient["lsa_e"],
            "lsa_i": sample_patient["lsa_i"],
            "mmse_cutoff": sample_patient["mmse_cutoff"],
            "mfes_mean": sample_patient["mfes_mean"],
            "mfes_indoor": sample_patient["mfes_indoor_mean"],
            "mfes_outdoor": sample_patient["mfes_outdoor_mean"],
            "ssrs_total": sample_patient["ssrs_total"],
            "overall_barrier_index": prof["overall_barrier_index"],
            "profile_type": prof["profile_type"],
            "predicted_probability": risk["predicted_probability"],
        },
        "temporal_metrics": bundle["validation_metrics"],
        "bootstrap_scope": bench["bootstrap_scope"],
        "selection_bias_note": bench["selection_bias_note"],
        "nested_cv_models": [{k: v for k, v in m.items() if k != "oof_prob"} for m in bench["models"]],
        "recalibration_logistic": {
            "params": recal_log["recalibration_params"],
            "before": recal_log["before_metrics"],
            "after": recal_log["after_metrics"],
            "heldout_before": recal_log["heldout_before_metrics"],
            "heldout_after": recal_log["heldout_after_metrics"],
        },
        "recalibration_intercept_only": {
            "params": recal_int["recalibration_params"],
            "before": recal_int["before_metrics"],
            "after": recal_int["after_metrics"],
            "heldout_before": recal_int["heldout_before_metrics"],
            "heldout_after": recal_int["heldout_after_metrics"],
        },
        "input_scenarios_case72m": {
            "baseline_probability": sim["baseline_probability"],
            "ranked_single_inputs": sim["ranked_modifiable_levers"],
            "combined_tug_bi_mfes_gds_ssrs": next(s for s in sim["scenarios"] if s["scenario"] == "combined_tug_bi_mfes_gds_ssrs"),
        },
    }
    (outdir / "reproduced_metrics.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()

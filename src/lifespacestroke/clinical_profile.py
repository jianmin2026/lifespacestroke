"""Webber conical mobility profiling, evidence-informed nursing foci, and printable follow-up sheet."""
from __future__ import annotations
from html import escape
from pathlib import Path
from typing import Any, Dict, List, Optional
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def _clip100(val: float) -> float:
    return round(float(max(0.0, min(100.0, val))), 1)


def _observed(value: Any) -> bool:
    return value is not None and np.isfinite(float(value))


def build_webber_profile(scored_patient: Dict[str, Any]) -> Dict[str, Any]:
    """Map a scored stroke patient onto Webber's 5 mobility determinant domains (0=optimal, 100=high barrier)."""
    # 1. Physical domain: BI, TUG, NIHSS, fall history
    phys_parts = []
    if _observed(scored_patient.get("bi_total")):
        phys_parts.append((100.0 - float(scored_patient["bi_total"])) * 1.15)
    if _observed(scored_patient.get("tug_seconds")):
        tug = float(scored_patient["tug_seconds"])
        phys_parts.append(min(100.0, max(0.0, (tug - 8.0) / 22.0 * 100.0)))
    if _observed(scored_patient.get("nihss")):
        phys_parts.append(min(100.0, float(scored_patient["nihss"]) / 15.0 * 100.0))
    if _observed(scored_patient.get("fall_history_1yr")):
        phys_parts.append(80.0 if scored_patient["fall_history_1yr"] else 0.0)
    physical_burden = _clip100(np.mean(phys_parts)) if phys_parts else None

    # 2. Cognitive domain: education-stratified MMSE
    cog_burden = None
    if _observed(scored_patient.get("mmse_score")):
        mmse = float(scored_patient["mmse_score"])
        cutoff = float(scored_patient.get("mmse_cutoff", 24))
        if mmse <= cutoff:
            cog_burden = _clip100(65.0 + (cutoff - mmse) / max(cutoff, 1.0) * 35.0)
        else:
            cog_burden = _clip100((30.0 - mmse) / max(30.0 - cutoff, 1.0) * 45.0)

    # 3. Psychological domain: GDS-15 + MFES (extra weight on outdoor fear of falling)
    psy_parts = []
    if _observed(scored_patient.get("gds15_total")):
        psy_parts.append(min(100.0, float(scored_patient["gds15_total"]) / 12.0 * 100.0))
    if _observed(scored_patient.get("mfes_mean")):
        psy_parts.append(min(100.0, max(0.0, (10.0 - float(scored_patient["mfes_mean"])) / 8.0 * 100.0)))
    if _observed(scored_patient.get("mfes_outdoor_mean")):
        psy_parts.append(min(100.0, max(0.0, (10.0 - float(scored_patient["mfes_outdoor_mean"])) / 8.0 * 100.0)))
    psych_burden = _clip100(np.mean(psy_parts)) if psy_parts else None

    # 4. Social domain: SSRS (12-66, lower = higher barrier)
    social_burden = None
    if _observed(scored_patient.get("ssrs_total")):
        ssrs = float(scored_patient["ssrs_total"])
        social_burden = _clip100((55.0 - ssrs) / 40.0 * 100.0)

    # 5. Physical & Financial Environment domain: stairs vs elevator, rural vs urban, income
    env_parts = []
    housing = str(scored_patient.get("housing") or "").strip().casefold()
    if housing in {"stairs", "walkup", "步梯", "elevator", "电梯"}:
        env_parts.append(80.0 if housing in {"stairs", "walkup", "步梯"} else 20.0)
    residence = str(scored_patient.get("residence") or "").strip().casefold()
    if residence in {"rural", "农村", "urban", "城市"}:
        env_parts.append(70.0 if residence in {"rural", "农村"} else 25.0)
    if _observed(scored_patient.get("monthly_income")):
        inc = float(scored_patient["monthly_income"])
        env_parts.append(80.0 if inc < 2000 else (45.0 if inc < 4000 else 15.0))
    env_burden = _clip100(np.mean(env_parts)) if env_parts else None

    domains = {
        "physical": physical_burden,
        "cognitive": cog_burden,
        "psychological": psych_burden,
        "social": social_burden,
        "environment_financial": env_burden,
    }
    observed = {domain: burden for domain, burden in domains.items() if burden is not None}

    return {
        "profile_type": "webber_inspired_heuristic_unvalidated",
        "patient": scored_patient,
        "domain_burdens": domains,
        "dominant_barrier": max(observed, key=observed.get) if observed else None,
        "insufficient_domains": [domain for domain in domains if domain not in observed],
        "observed_domain_count": len(observed),
        "overall_barrier_index": _clip100(np.mean(list(observed.values()))) if len(observed) >= 2 else None,
    }


def normalize_language(lang: Any) -> str:
    return "zh" if str(lang).strip().lower() == "zh" else "en"


def generate_nursing_foci(profile: Dict[str, Any], lang: str = "zh") -> List[Dict[str, str]]:
    """An illustrative follow-up organization aid only (unvalidated heuristic; not clinical decision support or triage)."""
    lang = normalize_language(lang)
    p = profile["patient"]
    foci: List[Dict[str, str]] = []

    def add(priority: str, domain_zh: str, domain_en: str, msg_zh: str, msg_en: str):
        foci.append({
            "priority": priority,
            "domain": domain_zh if lang == "zh" else domain_en,
            "action": msg_zh if lang == "zh" else msg_en,
        })

    required_scales = {
        "LSA-C": "lsa_total", "BI": "bi_total", "TUG": "tug_seconds",
        "MMSE": "mmse_score", "GDS-15": "gds15_total", "MFES": "mfes_mean", "SSRS": "ssrs_total",
    }
    missing = [scale for scale, field in required_scales.items() if not _observed(p.get(field))]
    missing_domains = {
        "physical": ("Physical", "身体功能"),
        "cognitive": ("Cognitive", "认知功能"),
        "psychological": ("Psychological", "心理"),
        "social": ("Social", "社会支持"),
        "environment_financial": ("Environmental/financial", "环境与经济"),
    }
    absent = profile.get("insufficient_domains", [
        domain for domain, burden in profile["domain_burdens"].items() if burden is None
    ])
    stairs = str(p.get("housing", "")).lower() in {"stairs", "walkup", "步梯"}
    if missing or absent:
        add(
            "Assessment", "资料不足，暂无法生成护理建议", "Insufficient assessment data",
            "请补充评估：" + "、".join(missing + [missing_domains[domain][1] for domain in absent]) + "。",
            "Complete assessment for " + ", ".join(missing + [missing_domains[domain][0] for domain in absent]) + ".",
        )
        if len(absent) == len(missing_domains) and not stairs and not any(
            p.get(flag) for flag in ("restricted", "tug_impaired", "fall_history_1yr", "fear_of_falling",
                                     "gds15_positive", "cognitive_impairment", "ssrs_low")
        ):
            return foci

    if p.get("restricted"):
        add(
            "High", "生活空间总体", "Life-Space Mobility",
            f"当前 LSA-C 总分为 {p.get('lsa_total')} 分（≤60 受限），建议制定“室内→楼栋→社区”分级外出目标，并每 1–3 个月复评 LSA-C 追踪变化。",
            f"LSA-C score is {p.get('lsa_total')} (restricted <=60). Set graded mobility goals (home -> yard -> neighborhood) and re-assess every 1-3 months.",
        )

    if p.get("tug_impaired") or p.get("fall_history_1yr"):
        add(
            "High", "身体功能与防跌倒", "Physical & Fall Safety",
            f"TUG 为 {p.get('tug_seconds')} 秒（≥15s 高危）或近 1 年有跌倒史，优先联动康复师评估步态/下肢肌力与助行辅具适配。",
            f"TUG is {p.get('tug_seconds')}s (>=15s threshold) or prior fall reported. Coordinate physiotherapy for gait/balance training and assistive device fit.",
        )

    if p.get("fear_of_falling"):
        outdoor_note_zh = ""
        outdoor_note_en = ""
        if p.get("mfes_outdoor_mean") is not None and p.get("mfes_indoor_mean") is not None:
            if p["mfes_outdoor_mean"] < p["mfes_indoor_mean"] - 1.0:
                outdoor_note_zh = f"（尤其室外效能仅 {p['mfes_outdoor_mean']} 分，显著低于室内 {p['mfes_indoor_mean']} 分）"
                outdoor_note_en = f" (outdoor efficacy {p['mfes_outdoor_mean']} notably lower than indoor {p['mfes_indoor_mean']})"
        add(
            "High", "心理与跌倒效能", "Falls Efficacy",
            f"MFES 均分 {p.get('mfes_mean')} 分（<8 存在跌倒恐惧）{outdoor_note_zh}，建议开展陪护下渐进式户外脱敏行走与跌倒自我效能辅导。",
            f"MFES mean is {p.get('mfes_mean')} (<8, fear of falling){outdoor_note_en}. Implement supervised graded outdoor walking and confidence-building coaching.",
        )

    if p.get("gds15_positive"):
        add(
            "High", "心理情绪", "Depressive Symptoms",
            f"GDS-15 得分为 {p.get('gds15_total')} 分（≥5 筛查阳性），建议进一步心理/精神专科评估，并将情绪干预与日常活动计划同步推进。",
            f"GDS-15 score is {p.get('gds15_total')} (>=5 positive screen). Arrange clinical mental health evaluation alongside activity engagement.",
        )

    if p.get("cognitive_impairment"):
        add(
            "Medium", "认知功能", "Cognition",
            f"MMSE 为 {p.get('mmse_score')} 分（低于对应学历截断值 {p.get('mmse_cutoff')} 分），外出训练需简化指令、核查走失风险并加强家属协同。",
            f"MMSE is {p.get('mmse_score')} (<= education cutoff {p.get('mmse_cutoff')}). Simplify mobility cues, assess wandering safety, and engage caregivers.",
        )

    if p.get("ssrs_low"):
        add(
            "Medium", "社会支持", "Social Support",
            f"SSRS 总分 {p.get('ssrs_total')} 分（低社会支持），建议链接社区日间康复/病友互助资源，同时指导家属避免“过度替代”削弱患者自主移动意愿。",
            f"SSRS total is {p.get('ssrs_total')} (low support). Connect with community rehab/peer groups and coach family to avoid over-protective substitution.",
        )

    if stairs:
        add(
            "Medium", "居家物理环境", "Home Environment",
            "居住步梯无电梯环境，易形成“家门外第一道屏障”，建议评估楼梯扶手、便携助行器及错峰/陪护上下楼方案。",
            "Walk-up stairs without elevator create a primary threshold barrier; evaluate handrails, assistive devices, and assisted stair-transition plans.",
        )

    if not foci:
        add(
            "Routine", "常规维持", "Routine Maintenance",
            "各维度暂无突出高危短板，建议维持规律户外社交与步行习惯，每 3–6 个月常规复评 LSA-C。",
            "No major domain barriers flagged. Maintain regular community activity and re-evaluate LSA-C every 3-6 months.",
        )

    return foci


def plot_patient_conical_profile(profile: Dict[str, Any], out_path: str | Path, title: Optional[str] = None) -> Path:
    """Render a 2-panel clinical graphic: (A) Concentric LSA-C Life-Space Rings, (B) Webber 5-Domain Burden Radar."""
    p = profile["patient"]
    burdens = profile["domain_burdens"]
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fig = plt.figure(figsize=(10.2, 4.6), dpi=300, facecolor="white")
    # Panel A: Concentric Life-Space Rings
    ax1 = fig.add_subplot(1, 2, 1)
    ax1.set_aspect("equal")
    ax1.set_xlim(-5.8, 5.8)
    ax1.set_ylim(-5.8, 6.2)
    ax1.axis("off")

    ring_labels = [
        "L1: Other Rooms",
        "L2: Outside Home",
        "L3: Neighborhood",
        "L4: Within Town",
        "L5: Beyond Town",
    ]
    max_per_level = [8, 16, 24, 32, 40]
    for k in range(5, 0, -1):
        sub = p.get(f"ls{k}_score")
        ratio = float(sub) / max_per_level[k - 1] if _observed(sub) else 0.0
        label = f"{sub:.0f}/{max_per_level[k - 1]}" if _observed(sub) else "N/A"
        color = "#1B5E7A" if ratio >= 0.6 else ("#5FA2BA" if ratio > 0 else "#E9EEF1")
        alpha = 0.85 if ratio >= 0.6 else (0.75 if ratio > 0 else 0.9)
        circle = plt.Circle((0, 0), k, facecolor=color, edgecolor="#2C3E50", linewidth=1.1, alpha=alpha)
        ax1.add_patch(circle)
        y_pos = 0.0 if k == 1 else (k - 0.50)
        ax1.text(0, y_pos, f"{ring_labels[k - 1]}\n({label})",
                 ha="center", va="center", fontsize=6.9,
                 color="white" if ratio >= 0.6 else "#1E2D38", fontweight="bold" if ratio > 0 else "normal")

    lsa_tot = p.get("lsa_total")
    lsa_label = "N/A"
    if _observed(lsa_tot):
        status_txt = "Restricted (<=60)" if p.get("restricted") else "Unrestricted (>60)"
        lsa_label = f"{lsa_tot:.1f}/120  |  {status_txt}"
    ax1.set_title(
        f"A. Concentric Life-Space Map\nLSA-C = {lsa_label}",
        fontsize=10.5, fontweight="bold", color="#1E2D38", pad=8,
    )
    ax1.text(
        0, -5.55,
        f"Maximal (LSA-M): {p.get('lsa_m', '-')}   |   Equipment (LSA-E): {p.get('lsa_e', '-')}   |   Independent (LSA-I): {p.get('lsa_i', '-')}",
        ha="center", va="center", fontsize=8.3, color="#3A4F5C",
    )

    # Panel B: Webber 5-Domain Risk Burden Radar
    ax2 = fig.add_subplot(1, 2, 2, polar=True)
    labels = ["Physical\n(BI/TUG/NIHSS)", "Cognitive\n(MMSE)", "Psychological\n(GDS-15/MFES)", "Social\n(SSRS)", "Environment &\nFinancial"]
    values = [
        burdens["physical"],
        burdens["cognitive"],
        burdens["psychological"],
        burdens["social"],
        burdens["environment_financial"],
    ]
    angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
    values_closed = [np.nan if val is None else val for val in values + [values[0]]]
    angles_closed = angles + [angles[0]]

    ax2.set_theta_offset(np.pi / 2)
    ax2.set_theta_direction(-1)
    ax2.set_ylim(0, 100)
    ax2.set_yticks([25, 50, 75, 100])
    ax2.set_yticklabels(["25", "50", "75", "100"], fontsize=7.5, color="#5C6F7B")
    ax2.set_xticks(angles)
    ax2.set_xticklabels(labels, fontsize=8.0, color="#1E2D38", fontweight="bold")
    ax2.tick_params(axis="x", pad=16)
    ax2.plot(angles_closed, values_closed, color="#C0392B", linewidth=2.0)
    if all(val is not None for val in values):
        ax2.fill(angles_closed, values_closed, color="#E74C3C", alpha=0.22)
    for ang, val in zip(angles, values):
        if val is None:
            ax2.text(ang, 84, "N/A", ha="center", va="center", color="#5C6F7B", fontsize=8)
        else:
            ax2.scatter([ang], [val], color="#C0392B", s=26, zorder=4)
    overall = profile["overall_barrier_index"]
    overall_label = f"{overall:.1f}/100" if overall is not None else "N/A"
    ax2.set_title(
        f"B. Webber-Inspired Barrier Profile (Heuristic, Unvalidated)\nOverall Barrier Index = {overall_label}",
        fontsize=10.5, fontweight="bold", color="#1E2D38", pad=16,
    )

    if title:
        fig.suptitle(title, fontsize=11.5, fontweight="bold", y=0.99, color="#1B365D")
    fig.tight_layout(rect=[0, 0, 1, 0.94] if title else [0, 0, 1, 1])
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def render_clinical_report_html(
    profile: Dict[str, Any],
    risk_prediction: Optional[Dict[str, Any]] = None,
    lang: str = "zh",
) -> str:
    """Render a standalone 1-page printable clinical nursing follow-up sheet (HTML)."""
    lang = normalize_language(lang)
    p = profile["patient"]
    burdens = profile["domain_burdens"]
    foci = generate_nursing_foci(profile, lang=lang)

    title = "社区老年脑卒中患者生活空间多维护理随访评估单" if lang == "zh" else "Post-Stroke Life-Space Multidimensional Nursing Follow-Up Sheet"
    disclaimer = (
        "注：Webber 五维障碍指数为启发式参考评分；若使用内置演示模型，预测概率仅作功能演示，具体随访方案由医护结合临床实际决定。"
        if lang == "zh"
        else "Note: The Webber-inspired barrier index is a heuristic summary; built-in demo model probabilities illustrate software functionality only and do not guide clinical decisions."
    )

    rows_html = "".join(
        f"<tr><td><strong>{escape(f['priority'])}</strong></td><td>{escape(f['domain'])}</td><td>{escape(f['action'])}</td></tr>"
        for f in foci
    )

    risk_html = ""
    if risk_prediction is not None:
        prob_pct = risk_prediction["predicted_probability"] * 100.0
        risk_lbl = risk_prediction.get("risk_tier_zh" if lang == "zh" else "risk_tier", "")
        risk_html = f"""
        <div class="card">
          <h3>{"预测模型风险评估（可插拔科室模型）" if lang == "zh" else "Predicted Life-Space Restriction Risk"}</h3>
          <p><strong>{"预测受限概率" if lang == "zh" else "Predicted Probability"}:</strong> {prob_pct:.1f}% ({escape(risk_lbl)})
             &nbsp;|&nbsp; <strong>{"模型版本" if lang == "zh" else "Model"}:</strong> {escape(str(risk_prediction.get('model_name', 'Demo')))}</p>
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<title>{escape(title)}</title>
<style>
  body {{ font-family: -apple-system, "PingFang SC", "Microsoft YaHei", Arial, sans-serif; color: #1e2d38; max-width: 820px; margin: 20px auto; padding: 16px; line-height: 1.5; }}
  h1 {{ font-size: 20px; color: #1b365d; border-bottom: 2px solid #1b5e7a; padding-bottom: 8px; }}
  h3 {{ font-size: 15px; color: #1b5e7a; margin: 14px 0 6px; }}
  .grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }}
  .card {{ background: #f6f9fb; border: 1px solid #d5e1e8; border-radius: 6px; padding: 10px 12px; margin-bottom: 10px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 6px; font-size: 13px; }}
  th, td {{ border: 1px solid #cfd9df; padding: 6px 8px; text-align: left; }}
  th {{ background: #e8f0f4; }}
  .badge-warn {{ color: #b71c1c; font-weight: bold; }}
  .badge-ok {{ color: #1b5e20; font-weight: bold; }}
  .footer {{ font-size: 11px; color: #5c6f7b; margin-top: 16px; border-top: 1px solid #d5e1e8; padding-top: 8px; }}
</style>
</head>
<body>
  <h1>{escape(title)}</h1>
  <div class="grid">
    <div class="card"><strong>ID:</strong> {escape(str(p.get('patient_id')))}<br><strong>{"年龄/性别" if lang=='zh' else "Age/Sex"}:</strong> {p.get('age')} / {escape(str(p.get('sex')))}</div>
    <div class="card"><strong>LSA-C:</strong> <span class="{'badge-warn' if p.get('restricted') else 'badge-ok'}">{p.get('lsa_total')} / 120</span><br><strong>LSA-M / I:</strong> {p.get('lsa_m','-')} / {p.get('lsa_i','-')}</div>
    <div class="card"><strong>{"居住/辅具" if lang=='zh' else "Housing/Device"}:</strong> {escape(str(p.get('housing')))} / {p.get('assistive_device')}<br><strong>{"综合障碍指数" if lang=='zh' else "Barrier Index"}:</strong> {profile['overall_barrier_index']}/100</div>
  </div>
  <div class="card">
    <h3>{"7 大量表核定结果" if lang == "zh" else "Validated 7-Instrument Summary"}</h3>
    <table>
      <tr><th>{"量表" if lang=='zh' else "Scale"}</th><th>{"得分" if lang=='zh' else "Score"}</th><th>{"自动判读" if lang=='zh' else "Interpretation"}</th></tr>
      <tr><td>LSA-C</td><td>{p.get('lsa_total')}</td><td>{escape(str(p.get('mobility_tier_zh' if lang=='zh' else 'mobility_tier', '')))}</td></tr>
      <tr><td>Barthel Index (BI)</td><td>{p.get('bi_total')}</td><td>{escape(str(p.get('bi_tier_zh' if lang=='zh' else 'bi_tier', '')))}</td></tr>
      <tr><td>TUG</td><td>{p.get('tug_seconds')} s</td><td>{escape(str(p.get('tug_status_zh' if lang=='zh' else 'tug_status', '')))}</td></tr>
      <tr><td>MMSE</td><td>{p.get('mmse_score')} (cutoff ≤{p.get('mmse_cutoff')})</td><td>{escape(str(p.get('mmse_status_zh' if lang=='zh' else 'mmse_status', '')))}</td></tr>
      <tr><td>GDS-15</td><td>{p.get('gds15_total')}</td><td>{escape(str(p.get('gds15_tier_zh' if lang=='zh' else 'gds15_tier', '')))}</td></tr>
      <tr><td>MFES</td><td>{p.get('mfes_mean')} (In: {p.get('mfes_indoor_mean')} / Out: {p.get('mfes_outdoor_mean')})</td><td>{escape(str(p.get('mfes_status_zh' if lang=='zh' else 'mfes_status', '')))}</td></tr>
      <tr><td>SSRS</td><td>{p.get('ssrs_total')}</td><td>{escape(str(p.get('ssrs_tier_zh' if lang=='zh' else 'ssrs_tier', '')))}</td></tr>
    </table>
  </div>
  {risk_html}
  <div class="card">
    <h3>{"Webber 五维短板分布（0–100，越高越受限）" if lang == "zh" else "Webber 5-Domain Barriers (0-100)"}</h3>
    <p>Physical: <strong>{burdens['physical']}</strong> &nbsp;|&nbsp; Cognitive: <strong>{burdens['cognitive']}</strong> &nbsp;|&nbsp; Psychological: <strong>{burdens['psychological']}</strong> &nbsp;|&nbsp; Social: <strong>{burdens['social']}</strong> &nbsp;|&nbsp; Env/Financial: <strong>{burdens['environment_financial']}</strong></p>
  </div>
  <div class="card">
    <h3>{"优先护理随访关注点" if lang == "zh" else "Priority Nursing Follow-Up Foci"}</h3>
    <table>
      <tr><th>{"优先级" if lang=='zh' else "Priority"}</th><th>{"维度" if lang=='zh' else "Domain"}</th><th>{"建议措施" if lang=='zh' else "Suggested Focus"}</th></tr>
      {rows_html}
    </table>
  </div>
  <div class="footer">{escape(disclaimer)}</div>
</body>
</html>"""

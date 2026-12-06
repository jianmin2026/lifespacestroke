"""Tablet-first 4-step bedside rounding PWA UI wired live to the lifespacestroke backend.

Supports 7 interface languages (en, zh, fr, de, es, ja, ko) with automatic browser
language detection (defaulting to English) and an instant top-bar switcher. Clinical
instrument items (BI, GDS-15, LSA-C) and printable reports use standardized English
or Chinese phrasing to avoid unvalidated ad hoc translations of clinical scales.
"""
from __future__ import annotations

PWA_MANIFEST_JSON = """{
  "name": "LifeSpace-Stroke Clinical Follow-Up",
  "short_name": "LifeSpace",
  "start_url": "/",
  "display": "standalone",
  "orientation": "portrait-primary",
  "background_color": "#e8eff5",
  "theme_color": "#0d4f63",
  "description": "Offline-first bedside life-space mobility assessment, pseudonymized longitudinal tracking, and model-input scenario calculator."
}
"""

INDEX_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="LifeSpace">
<meta name="theme-color" content="#0d4f63">
<link rel="manifest" href="/manifest.json">
<title>LifeSpace-Stroke · Bedside Follow-Up Workbench</title>
<style>
  :root {
    --brand: #0d5c75;
    --brand-dark: #0a3c4d;
    --brand-soft: #e6f4f7;
    --shell-bg: #dce5ee;
    --app-bg: #f4f7fa;
    --card: #ffffff;
    --border: #dfe7ef;
    --text: #102436;
    --muted: #5c7082;
    --danger: #c62828;
    --danger-bg: #fdecec;
    --amber: #b45309;
    --amber-bg: #fef3c7;
    --ok: #15803d;
    --ok-bg: #e7f6ec;
    --radius: 16px;
    --tap: 48px;
  }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  html, body {
    margin: 0; padding: 0; height: 100%; overflow: hidden;
    background: var(--shell-bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", "Hiragino Sans", "Malgun Gothic", "Helvetica Neue", sans-serif;
  }
  .app-shell {
    height: 100dvh; max-width: 820px; margin: 0 auto;
    background: var(--app-bg);
    display: flex; flex-direction: column; position: relative;
    box-shadow: 0 0 40px rgba(10, 36, 54, 0.14);
  }
  @media (max-width: 820px) { .app-shell { max-width: 100%; box-shadow: none; } }

  .topbar {
    height: 58px; flex-shrink: 0;
    background: var(--brand-dark); color: #fff;
    padding: 0 14px; display: flex; align-items: center; justify-content: space-between; gap: 8px;
  }
  .topbar-title { font-size: 15.5px; font-weight: 700; display: flex; align-items: center; gap: 8px; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .dot-live { width: 8px; height: 8px; border-radius: 50%; background: #4ade80; box-shadow: 0 0 0 3px rgba(74,222,128,0.25); flex-shrink: 0; }
  .topbar-right { display: flex; align-items: center; gap: 6px; flex-shrink: 0; }
  .chip-top {
    padding: 5px 10px; border-radius: 999px; font-size: 12px; font-weight: 600;
    background: rgba(255,255,255,0.16); color: #fff; border: none; cursor: pointer;
  }
  .lang-select {
    width: auto; min-height: 30px; padding: 4px 8px; border-radius: 999px;
    font-size: 12px; font-weight: 700;
    background: rgba(255,255,255,0.16); color: #fff;
    border: 1px solid rgba(255,255,255,0.28); cursor: pointer;
  }
  .lang-select option { color: #102436; background: #fff; }
  .demo-strip {
    background: #fef3c7; color: #92400e; border-bottom: 1px solid #fcd34d;
    padding: 6px 14px; font-size: 12px; font-weight: 700; text-align: center;
    display: none; flex-shrink: 0;
  }
  .step-bar {
    flex-shrink: 0; background: #fff; border-bottom: 1px solid var(--border);
    padding: 10px 16px 12px;
  }
  .step-dots { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }
  .step-node { display: flex; flex-direction: column; align-items: center; gap: 4px; cursor: pointer; opacity: 0.48; }
  .step-node.active, .step-node.done { opacity: 1; }
  .step-line { height: 5px; width: 100%; border-radius: 99px; background: #dce5ee; }
  .step-node.active .step-line { background: var(--brand); }
  .step-node.done .step-line { background: var(--ok); }
  .step-lbl { font-size: 11px; font-weight: 700; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }

  .screen-body { flex: 1; overflow-y: auto; -webkit-overflow-scrolling: touch; padding: 16px 16px 24px; }
  .view, .wiz-step { display: none; }
  .view.active, .wiz-step.active { display: block; }

  .card {
    background: var(--card); border: 1px solid var(--border);
    border-radius: var(--radius); padding: 16px; margin-bottom: 14px;
    box-shadow: 0 2px 8px rgba(15, 41, 66, 0.04);
  }
  .card-hd {
    font-size: 15px; font-weight: 700; color: var(--brand-dark);
    margin: 0 0 12px; display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;
  }
  .sub-txt { font-size: 12.5px; color: var(--muted); line-height: 1.5; }

  .field-grp { margin-bottom: 14px; }
  .field-lbl { display: block; font-size: 13px; font-weight: 600; color: var(--muted); margin-bottom: 6px; }
  input[type="text"], input[type="date"], input[type="password"], input[type="number"], select, textarea {
    width: 100%; min-height: var(--tap); padding: 10px 14px;
    border: 1.5px solid #cbd7e2; border-radius: 12px;
    font-size: 15px; color: var(--text); background: #fff; font-family: inherit;
  }
  input:focus, select:focus, textarea:focus { outline: none; border-color: var(--brand); box-shadow: 0 0 0 3px rgba(13,92,117,0.12); }

  .seg-grid { display: grid; gap: 8px; }
  .seg-2 { grid-template-columns: repeat(2, 1fr); }
  .seg-3 { grid-template-columns: repeat(3, 1fr); }
  .seg-4 { grid-template-columns: repeat(4, 1fr); }
  .tap-btn {
    min-height: var(--tap); padding: 8px 10px;
    border: 1.5px solid #cbd7e2; border-radius: 12px;
    background: #fff; color: var(--text); font-size: 13.5px; font-weight: 600;
    cursor: pointer; display: flex; flex-direction: column; align-items: center; justify-content: center;
    text-align: center; transition: 0.12s ease; user-select: none;
  }
  .tap-btn small { font-size: 11px; font-weight: 500; color: var(--muted); margin-top: 2px; }
  .tap-btn.active { background: var(--brand-soft); border-color: var(--brand); color: var(--brand-dark); }
  .tap-btn.active small { color: var(--brand); }
  .tap-btn.warn.active { background: var(--danger-bg); border-color: var(--danger); color: var(--danger); }

  .stepper-row {
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    padding: 12px 14px; border: 1px solid var(--border); border-radius: 14px; background: #fafcfe;
    margin-bottom: 10px;
  }
  .stepper-meta strong { display: block; font-size: 14.5px; }
  .stepper-meta span { font-size: 12px; color: var(--muted); }
  .stepper-ctrl { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }
  .step-pm {
    width: 44px; height: 44px; border-radius: 12px; border: 1.5px solid #cbd7e2;
    background: #fff; font-size: 22px; font-weight: 700; color: var(--brand-dark);
    cursor: pointer; display: flex; align-items: center; justify-content: center;
  }
  .step-pm:active { background: var(--brand-soft); }
  .step-val {
    width: 72px; min-height: 44px; text-align: center; font-size: 17px; font-weight: 800;
    padding: 6px; border: 1.5px solid var(--border); border-radius: 10px; background: #fff;
  }

  .watch-box {
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    background: linear-gradient(135deg, #f0f8fa 0%, #e4f2f6 100%);
    border: 1.5px solid #b8dce6; border-radius: 14px; padding: 14px 16px; margin-bottom: 10px;
  }
  .watch-digits { font-size: 32px; font-weight: 800; font-variant-numeric: tabular-nums; color: var(--brand-dark); }
  .watch-digits.danger { color: var(--danger); }
  .watch-btn {
    min-height: 50px; padding: 0 20px; border-radius: 14px; border: none;
    background: var(--brand); color: #fff; font-size: 14.5px; font-weight: 700; cursor: pointer;
  }
  .watch-btn.running { background: var(--danger); }

  .checklist { display: none; margin-top: 10px; border-top: 1px dashed var(--border); padding-top: 10px; }
  .checklist.open { display: block; }
  .chk-row {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 8px 0; border-bottom: 1px solid #f0f4f8; font-size: 13px;
  }
  .chk-row:last-child { border-bottom: none; }
  .mini-pills { display: flex; gap: 5px; flex-shrink: 0; }
  .mini-pill {
    min-width: 36px; height: 34px; padding: 0 9px; border-radius: 9px;
    border: 1.5px solid #cbd7e2; background: #fff; font-size: 12.5px; font-weight: 700; cursor: pointer;
  }
  .mini-pill.active { background: var(--brand); border-color: var(--brand); color: #fff; }

  .lsa-card {
    border: 1.5px solid var(--border); border-radius: 16px; padding: 14px;
    margin-bottom: 12px; background: #fff; transition: 0.15s;
  }
  .lsa-card.on { border-color: var(--brand); background: #f8fcfd; }
  .lsa-top { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  .lsa-switch {
    min-width: 84px; height: 40px; border-radius: 99px; border: none;
    font-size: 13.5px; font-weight: 700; cursor: pointer;
    background: #e2e8f0; color: #475569;
  }
  .lsa-card.on .lsa-switch { background: var(--brand); color: #fff; }
  .lsa-sub { display: none; margin-top: 12px; padding-top: 12px; border-top: 1px solid #e2eef2; }
  .lsa-card.on .lsa-sub { display: block; }

  .hero-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 12px; }
  .hero-tile {
    border-radius: 14px; padding: 14px; text-align: center;
    background: #f8fafc; border: 1.5px solid var(--border);
  }
  .hero-num { font-size: 32px; font-weight: 800; line-height: 1.1; margin: 4px 0; }
  .hero-num.red { color: var(--danger); }
  .hero-num.amber { color: var(--amber); }
  .hero-num.green { color: var(--ok); }
  .banner {
    padding: 12px 14px; border-radius: 12px; font-size: 13.5px; font-weight: 600;
    margin-bottom: 12px; line-height: 1.45;
  }
  .banner.red { background: var(--danger-bg); color: #991b1b; border: 1px solid #f5c2c2; }
  .banner.amber { background: var(--amber-bg); color: #92400e; border: 1px solid #fcd34d; }
  .banner.green { background: var(--ok-bg); color: #166534; border: 1px solid #bbf7d0; }
  .banner.info { background: var(--brand-soft); color: var(--brand-dark); border: 1px solid #b8dce6; }

  .bar-row { display: flex; align-items: center; gap: 10px; margin: 8px 0; font-size: 13px; }
  .bar-track { flex: 1; height: 10px; border-radius: 99px; background: #e8eff5; overflow: hidden; }
  .bar-fill { height: 100%; border-radius: 99px; background: var(--brand); }
  .bar-fill.high { background: var(--danger); }

  .slider-card { background: #f8fbfd; border: 1px solid #d5e6ed; border-radius: 14px; padding: 12px 14px; margin-bottom: 10px; }
  .slider-head { display: flex; justify-content: space-between; font-size: 13.5px; font-weight: 700; margin-bottom: 6px; }
  input[type="range"] { width: 100%; height: 28px; accent-color: var(--brand); }

  .btn {
    min-height: var(--tap); padding: 0 18px; border-radius: 14px; border: none;
    font-size: 14.5px; font-weight: 700; cursor: pointer; display: inline-flex;
    align-items: center; justify-content: center; gap: 6px; font-family: inherit;
  }
  .btn-primary { background: var(--brand); color: #fff; }
  .btn-success { background: var(--ok); color: #fff; }
  .btn-outline { background: #fff; color: var(--brand-dark); border: 1.5px solid var(--brand); }
  .btn-ghost { background: #edf2f7; color: var(--text); }
  .btn-danger { background: var(--danger-bg); color: var(--danger); }
  .btn-full { width: 100%; }

  .wiz-footer {
    flex-shrink: 0; background: #fff; border-top: 1px solid var(--border);
    padding: 10px 16px; display: flex; align-items: center; justify-content: space-between; gap: 10px;
  }
  .live-pill {
    font-size: 12.5px; font-weight: 700; color: var(--brand-dark);
    background: var(--brand-soft); padding: 6px 12px; border-radius: 99px;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }

  .bottom-nav {
    height: 66px; flex-shrink: 0; background: #fff; border-top: 1px solid var(--border);
    display: grid; grid-template-columns: repeat(3, 1fr);
    padding-bottom: env(safe-area-inset-bottom, 0px);
  }
  .bnav-item {
    border: none; background: transparent; cursor: pointer;
    display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px;
    color: var(--muted); font-size: 11.5px; font-weight: 700;
  }
  .bnav-item .ico { font-size: 20px; line-height: 1; }
  .bnav-item.active { color: var(--brand); }

  .pat-row {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 14px; border: 1.5px solid var(--border); border-radius: 14px;
    margin-bottom: 10px; background: #fff; cursor: pointer;
  }
  .pat-row.selected { border-color: var(--brand); background: var(--brand-soft); }
  .tag-pill { padding: 4px 9px; border-radius: 99px; font-size: 11.5px; font-weight: 700; }
  .tag-red { background: var(--danger-bg); color: var(--danger); }
  .tag-amber { background: var(--amber-bg); color: var(--amber); }
  .tag-green { background: var(--ok-bg); color: var(--ok); }
  .tag-gray { background: #edf2f7; color: #475569; }

  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { padding: 8px 6px; border-bottom: 1px solid var(--border); text-align: left; }
  th { color: var(--muted); font-size: 12px; }

  .modal-mask {
    position: fixed; inset: 0; background: rgba(10, 28, 44, 0.55);
    display: none; align-items: flex-end; justify-content: center; z-index: 100;
  }
  .modal-mask.open { display: flex; }
  .lock-overlay {
    position: fixed; inset: 0; background: rgba(15, 41, 66, 0.92);
    backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px);
    display: none; align-items: center; justify-content: center; z-index: 90; padding: 20px;
  }
  .lock-overlay.open { display: flex; }
  .lock-card {
    width: 100%; max-width: 420px; background: #fff; border-radius: 20px;
    padding: 26px 22px; text-align: center; box-shadow: 0 18px 48px rgba(0, 0, 0, 0.28);
  }
  .step-pm:disabled { opacity: 0.35; cursor: not-allowed; }
  .mini-pill:disabled { opacity: 0.45; cursor: not-allowed; }
  .sheet {
    width: 100%; max-width: 640px; background: #fff;
    border-radius: 22px 22px 0 0; padding: 20px 18px 28px;
    max-height: 85dvh; overflow-y: auto;
  }
  .star-bar { display: flex; gap: 10px; margin: 8px 0 14px; }
  .star-btn { width: 48px; height: 48px; border-radius: 12px; border: 1.5px solid var(--border); background: #fff; font-size: 24px; cursor: pointer; color: #cbd5e1; }
  .star-btn.on { color: #f59e0b; border-color: #fcd34d; background: #fffbeb; }

  #toast {
    position: fixed; top: 68px; left: 50%; transform: translateX(-50%);
    z-index: 200; max-width: 90%; width: max-content;
    padding: 12px 18px; border-radius: 12px; color: #fff;
    font-size: 13.5px; font-weight: 700; box-shadow: 0 8px 26px rgba(0,0,0,0.22); display: none;
  }
  #toast.ok { background: #15803d; }
  #toast.err { background: #b91c1c; }
  #toast.info { background: #0d5c75; }
  .mono { font-family: Menlo, Consolas, monospace; font-size: 11.5px; word-break: break-all; }
</style>
</head>
<body>

<div class="app-shell">
  <header class="topbar">
    <div class="topbar-title"><span class="dot-live"></span><span data-i18n="app_title">LifeSpace Follow-Up</span></div>
    <div class="topbar-right">
      <select class="lang-select" id="lang-select" aria-label="Language" onchange="setLang(this.value)">
        <option value="en">EN</option>
        <option value="zh">中文</option>
        <option value="fr">FR</option>
        <option value="de">DE</option>
        <option value="es">ES</option>
        <option value="ja">日本語</option>
        <option value="ko">한국어</option>
      </select>
      <span class="chip-top" id="hdr-timer" style="display:none;">⏱ 15:00</span>
      <button class="chip-top" id="hdr-user" onclick="openAccountSheet()" data-i18n="not_signed_in">Sign in</button>
    </div>
  </header>

  <div class="demo-strip" id="demo-strip" data-i18n="demo_banner">
    ⚠️ SYNTHETIC DEMO MODE — Functional demonstration only; do not enter real patient data or expose to clinical networks.
  </div>

  <div class="step-bar" id="wiz-progress">
    <div class="step-dots">
      <div class="step-node active" id="sn-0" onclick="goStep(0)"><div class="step-line"></div><span class="step-lbl" data-i18n="step0">1. Intake</span></div>
      <div class="step-node" id="sn-1" onclick="goStep(1)"><div class="step-line"></div><span class="step-lbl" data-i18n="step1">2. Scales</span></div>
      <div class="step-node" id="sn-2" onclick="goStep(2)"><div class="step-line"></div><span class="step-lbl" data-i18n="step2">3. Life-Space</span></div>
      <div class="step-node" id="sn-3" onclick="goStep(3)"><div class="step-line"></div><span class="step-lbl" data-i18n="step3">4. Summary</span></div>
    </div>
  </div>

  <div class="screen-body" id="scroll-area">
    <!-- ==================== VIEW 0: 4-STEP BEDSIDE WIZARD ==================== -->
    <div class="view active" id="view0">

      <!-- STEP 1/4 -->
      <div class="wiz-step active" id="step0">
        <div class="banner info" style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap;">
          <span data-i18n-html="pii_notice">🛡️ <strong>Pseudonymized intake:</strong> Enter a study ID only (no name, phone, national ID, address, or MRN).</span>
          <button class="mini-pill" style="border-color:var(--brand); color:var(--brand);" onclick="testPiiFirewall()" data-i18n="test_pii">Test ID check</button>
        </div>

        <div class="card">
          <div class="card-hd">
            <span data-i18n="intake_card">Participant Follow-Up Intake</span>
            <div style="display:flex; gap:6px;">
              <button class="mini-pill" onclick="startNewParticipant()" data-i18n="new_participant">+ New</button>
              <button class="mini-pill" onclick="switchView(1)" data-i18n="load_existing">Load existing →</button>
            </div>
          </div>
          <div class="field-grp">
            <label class="field-lbl" data-i18n="study_id_lbl">Study ID (ASCII letters, digits, hyphens only)</label>
            <input type="text" id="study_id" value="IMMU-2026-004" data-i18n-ph="study_id_ph" placeholder="e.g., IMMU-2026-004" onchange="onStudyIdChange(this)">
          </div>
          <div class="seg-grid seg-2" style="margin-bottom:14px;">
            <div>
              <label class="field-lbl" data-i18n="visit_date_lbl">Visit date</label>
              <input type="date" id="visit_date">
            </div>
            <div>
              <label class="field-lbl" data-i18n="visit_label_lbl">Visit milestone</label>
              <select id="visit_label">
                <option value="Baseline" data-i18n="vl_base">Baseline</option>
                <option value="1-Month Follow-up" data-i18n="vl_1m">1-Month Follow-up</option>
                <option value="3-Month Follow-up" selected data-i18n="vl_3m">3-Month Follow-up</option>
                <option value="6-Month Follow-up" data-i18n="vl_6m">6-Month Follow-up</option>
                <option value="Community Visit" data-i18n="vl_comm">Community Visit</option>
              </select>
            </div>
          </div>

          <div class="field-grp">
            <label class="field-lbl" data-i18n="sex_lbl">Sex</label>
            <div class="seg-grid seg-2" id="sg-sex">
              <div class="tap-btn active" data-val="male" onclick="pickSeg('sg-sex',this)" data-i18n="sex_male">👨 Male</div>
              <div class="tap-btn" data-val="female" onclick="pickSeg('sg-sex',this)" data-i18n="sex_female">👩 Female</div>
            </div>
          </div>

          <div class="field-grp">
            <label class="field-lbl" data-i18n="edu_lbl">Education (sets MMSE cognitive cutoff)</label>
            <div class="seg-grid seg-3" id="sg-edu">
              <div class="tap-btn" data-val="illiterate" onclick="pickSeg('sg-edu',this)" data-i18n-html="edu_illit">No formal<small>MMSE ≤17</small></div>
              <div class="tap-btn active" data-val="primary" onclick="pickSeg('sg-edu',this)" data-i18n-html="edu_prim">Primary<small>MMSE ≤20</small></div>
              <div class="tap-btn" data-val="secondary_plus" onclick="pickSeg('sg-edu',this)" data-i18n-html="edu_sec">Secondary+<small>MMSE ≤24</small></div>
            </div>
          </div>

          <div class="field-grp" style="margin-bottom:0;">
            <label class="field-lbl" data-i18n="env_lbl">Home environment &amp; fall history (multi-select)</label>
            <div class="seg-grid seg-2">
              <div class="tap-btn active" id="chip-stairs" onclick="toggleChip(this)" data-i18n="chip_stairs">🪜 Walk-up stairs</div>
              <div class="tap-btn" id="chip-rural" onclick="toggleChip(this)" data-i18n="chip_rural">🌾 Rural / suburban</div>
              <div class="tap-btn active" id="chip-device" onclick="toggleChip(this)" data-i18n="chip_device">🦯 Assistive device</div>
              <div class="tap-btn warn active" id="chip-fall" onclick="toggleChip(this)" data-i18n="chip_fall">⚠️ Fall in past year</div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-hd"><span data-i18n="baseline_card">Clinical Baseline Variables</span></div>
          <div class="stepper-row">
            <div class="stepper-meta"><strong data-i18n="age_lbl">Age</strong><span data-i18n="age_sub">Years (60–100)</span></div>
            <div class="stepper-ctrl">
              <button class="step-pm" onclick="bump('age',-1,50,105)">−</button>
              <input class="step-val" id="age" type="number" value="72" readonly>
              <button class="step-pm" onclick="bump('age',1,50,105)">+</button>
            </div>
          </div>
          <div class="stepper-row">
            <div class="stepper-meta"><strong data-i18n="nihss_lbl">Admission NIHSS</strong><span data-i18n="nihss_sub">Stroke severity (0–42)</span></div>
            <div class="stepper-ctrl">
              <button class="step-pm" onclick="bump('nihss',-1,0,42)">−</button>
              <input class="step-val" id="nihss" type="number" value="6" readonly>
              <button class="step-pm" onclick="bump('nihss',1,0,42)">+</button>
            </div>
          </div>
          <div class="stepper-row">
            <div class="stepper-meta"><strong data-i18n="comorb_lbl">Comorbidity count</strong><span data-i18n="comorb_sub">Hypertension, diabetes, AF, etc.</span></div>
            <div class="stepper-ctrl">
              <button class="step-pm" onclick="bump('comorbidity_count',-1,0,12)">−</button>
              <input class="step-val" id="comorbidity_count" type="number" value="3" readonly>
              <button class="step-pm" onclick="bump('comorbidity_count',1,0,12)">+</button>
            </div>
          </div>
          <div class="stepper-row">
            <div class="stepper-meta"><strong data-i18n="income_lbl">Monthly household income</strong><span data-i18n="income_sub">CNY (step 500)</span></div>
            <div class="stepper-ctrl">
              <button class="step-pm" onclick="bump('monthly_income',-500,500,30000)">−</button>
              <input class="step-val" id="monthly_income" type="number" value="2200" readonly>
              <button class="step-pm" onclick="bump('monthly_income',500,500,30000)">+</button>
            </div>
          </div>
          <div class="seg-grid seg-2" style="margin-top:8px;">
            <div>
              <label class="field-lbl" data-i18n="bmi_lbl">BMI (kg/m², optional)</label>
              <input type="number" id="bmi" step="0.1" data-i18n-ph="opt_ph" placeholder="Leave blank if unmeasured" onchange="evaluateLive()">
            </div>
            <div>
              <label class="field-lbl" data-i18n="dur_lbl">Stroke duration (months, optional)</label>
              <input type="number" id="stroke_duration_months" min="0" max="360" data-i18n-ph="opt_ph" placeholder="Leave blank if unmeasured" onchange="evaluateLive()">
            </div>
          </div>
        </div>
      </div>

      <!-- STEP 2/4 -->
      <div class="wiz-step" id="step1">
        <div class="banner info" id="scale-lang-note" style="display:none;"></div>

        <div class="card">
          <div class="card-hd">
            <span data-i18n="tug_hd">① Timed Up-and-Go (TUG)</span>
            <span class="sub-txt" data-i18n="tug_cut">≥15 s indicates mobility impairment</span>
          </div>
          <div class="watch-box">
            <div>
              <div class="watch-digits danger" id="tug-display">17.5 s</div>
              <div class="sub-txt" id="tug-status">Mobility impairment (≥15 s)</div>
            </div>
            <button class="watch-btn" id="watch-btn" onclick="toggleStopwatch()" data-i18n="watch_start">⏱ Start timer</button>
          </div>
          <div class="stepper-row" style="margin-bottom:0;">
            <div class="stepper-meta"><strong data-i18n="tug_adj">Manual adjustment</strong><span data-i18n="tug_step">±0.5 s per tap</span></div>
            <div class="stepper-ctrl">
              <button class="step-pm" onclick="bumpTug(-0.5)">−</button>
              <input class="step-val" id="tug" type="number" value="17.5" step="0.1" readonly>
              <button class="step-pm" onclick="bumpTug(0.5)">+</button>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-hd">
            <span data-i18n="bi_hd">② Barthel Index (BI, 0–100)</span>
            <button class="mini-pill" onclick="toggleChecklist('chk-bi')" data-i18n="bi_chk">Item checklist ▾</button>
          </div>
          <div class="stepper-row" style="margin-bottom:0;">
            <div class="stepper-meta"><strong data-i18n="bi_tot">BI Total</strong><span data-i18n="bi_sub">Lower = higher ADL dependence</span></div>
            <div class="stepper-ctrl">
              <button class="step-pm" id="bi-minus" onclick="bumpScaleTotal('bi',-5,0,100)">−</button>
              <input class="step-val" id="bi" type="number" value="75" readonly>
              <button class="step-pm" id="bi-plus" onclick="bumpScaleTotal('bi',5,0,100)">+</button>
            </div>
          </div>
          <div class="checklist" id="chk-bi"></div>
        </div>

        <div class="card">
          <div class="card-hd">
            <span data-i18n="gds_hd">③ Geriatric Depression Scale (GDS-15, 0–15)</span>
            <button class="mini-pill" onclick="toggleChecklist('chk-gds')" data-i18n="gds_chk">15-item auto-reverse ▾</button>
          </div>
          <div class="stepper-row" style="margin-bottom:0;">
            <div class="stepper-meta"><strong data-i18n="gds_tot">GDS-15 Total</strong><span data-i18n="gds_sub">≥5 flags depressive symptoms</span></div>
            <div class="stepper-ctrl">
              <button class="step-pm" id="gds-minus" onclick="bumpScaleTotal('gds15',-1,0,15)">−</button>
              <input class="step-val" id="gds15" type="number" value="7" readonly>
              <button class="step-pm" id="gds-plus" onclick="bumpScaleTotal('gds15',1,0,15)">+</button>
            </div>
          </div>
          <div class="checklist" id="chk-gds"></div>
        </div>

        <div class="card">
          <div class="card-hd">
            <span data-i18n="mfes_hd">④ MFES Falls Efficacy (&lt;8.0 = fear of falling)</span>
            <span class="sub-txt" data-i18n="mfes_split">Indoor vs. outdoor split</span>
          </div>
          <div class="stepper-row">
            <div class="stepper-meta"><strong data-i18n="mfes_in_lbl">Indoor mean (items 1–10)</strong><span data-i18n="mfes_in_sub">Home confidence (0–10)</span></div>
            <div class="stepper-ctrl">
              <button class="step-pm" onclick="bumpFloat('mfes_in',-0.5,0,10)">−</button>
              <input class="step-val" id="mfes_in" type="number" value="8.4" readonly>
              <button class="step-pm" onclick="bumpFloat('mfes_in',0.5,0,10)">+</button>
            </div>
          </div>
          <div class="stepper-row" style="margin-bottom:0;">
            <div class="stepper-meta"><strong data-i18n="mfes_out_lbl">Outdoor mean (items 11–14)</strong><span data-i18n="mfes_out_sub">Community / street confidence (0–10)</span></div>
            <div class="stepper-ctrl">
              <button class="step-pm" onclick="bumpFloat('mfes_out',-0.5,0,10)">−</button>
              <input class="step-val" id="mfes_out" type="number" value="4.6" readonly>
              <button class="step-pm" onclick="bumpFloat('mfes_out',0.5,0,10)">+</button>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-hd"><span data-i18n="mmse_ssrs_hd">⑤ MMSE Cognition &amp; ⑥ SSRS Social Support</span></div>
          <div class="stepper-row">
            <div class="stepper-meta"><strong data-i18n="mmse_lbl">MMSE Total (0–30)</strong><span id="mmse-hint">Primary education cutoff: ≤20</span></div>
            <div class="stepper-ctrl">
              <button class="step-pm" onclick="bump('mmse',-1,0,30)">−</button>
              <input class="step-val" id="mmse" type="number" value="19" readonly>
              <button class="step-pm" onclick="bump('mmse',1,0,30)">+</button>
            </div>
          </div>
          <div class="stepper-row" style="margin-bottom:0;">
            <div class="stepper-meta"><strong data-i18n="ssrs_lbl">SSRS Total (12–66)</strong><span data-i18n="ssrs_sub">≤22 indicates low social support</span></div>
            <div class="stepper-ctrl">
              <button class="step-pm" onclick="bump('ssrs',-2,12,66)">−</button>
              <input class="step-val" id="ssrs" type="number" value="21" readonly>
              <button class="step-pm" onclick="bump('ssrs',2,12,66)">+</button>
            </div>
          </div>
        </div>
      </div>

      <!-- STEP 3/4 -->
      <div class="wiz-step" id="step2">
        <div class="banner info" data-i18n-html="lsa_banner">📍 Record each life-space zone reached in the <strong>past 4 weeks</strong>, with weekly frequency and independence.</div>
        <div id="lsa-cards"></div>
      </div>

      <!-- STEP 4/4 -->
      <div class="wiz-step" id="step3">
        <div class="card">
          <div class="card-hd">
            <span data-i18n="summary_hd">Assessment Summary</span>
            <span class="sub-txt" id="res-id-tag">IMMU-2026-004</span>
          </div>
          <div class="hero-grid">
            <div class="hero-tile">
              <div class="sub-txt" data-i18n="lsa_score_lbl">LSA-C Total Score</div>
              <div class="hero-num" id="res-lsa">--</div>
              <div class="sub-txt" id="res-lsa-sub">--</div>
            </div>
            <div class="hero-tile">
              <div class="sub-txt" data-i18n="model_prob_lbl">Modeled Restriction Prob.</div>
              <div class="hero-num" id="res-risk">--</div>
              <div class="sub-txt" id="res-risk-sub">--</div>
            </div>
          </div>
          <div id="res-save-banner"></div>
          <div class="seg-grid seg-2" style="margin-top:10px;">
            <button class="btn btn-success" onclick="saveEncryptedVisit()" data-i18n="btn_save">🔒 Save to SQLite</button>
            <button class="btn btn-outline" onclick="openPrintableReport()" data-i18n="btn_print">🖨️ Printable Sheet</button>
          </div>
        </div>

        <!-- MODEL-INPUT SCENARIO CALCULATOR (NON-CAUSAL) -->
        <div class="card" style="border-color:#9bd2dc;">
          <div class="card-hd">
            <span data-i18n="scen_hd">📊 Model-Input Scenario Calculator (Non-Causal)</span>
          </div>
          <div class="sub-txt" style="margin-bottom:8px;" data-i18n="scen_desc">Shows modeled probability change (Δ modeled risk) when altering input values; does not estimate causal treatment effects.</div>
          <div class="slider-card">
            <div class="slider-head"><span data-i18n="sl_tug">Scenario TUG (s)</span><span id="sim-tug-lbl">14.5 s</span></div>
            <input type="range" id="sim-tug" min="6" max="35" step="0.5" value="14.5" oninput="runWhatIf()">
          </div>
          <div class="slider-card">
            <div class="slider-head"><span data-i18n="sl_bi">Scenario Barthel Index</span><span id="sim-bi-lbl">85</span></div>
            <input type="range" id="sim-bi" min="0" max="100" step="5" value="85" oninput="runWhatIf()">
          </div>
          <div class="slider-card">
            <div class="slider-head"><span data-i18n="sl_mfes">Scenario MFES</span><span id="sim-mfes-lbl">9.0</span></div>
            <input type="range" id="sim-mfes" min="0" max="10" step="0.2" value="9.0" oninput="runWhatIf()">
          </div>
          <div class="slider-card">
            <div class="slider-head"><span data-i18n="sl_gds">Scenario GDS-15</span><span id="sim-gds-lbl">3</span></div>
            <input type="range" id="sim-gds" min="0" max="15" step="1" value="3" oninput="runWhatIf()">
          </div>
          <div class="slider-card">
            <div class="slider-head"><span data-i18n="sl_ssrs">Scenario SSRS</span><span id="sim-ssrs-lbl">31</span></div>
            <input type="range" id="sim-ssrs" min="12" max="66" step="1" value="31" oninput="runWhatIf()">
          </div>
          <div id="sim-banner" class="banner info" data-i18n="calculating">Calculating...</div>
          <div id="sim-levers"></div>
        </div>

        <div class="card">
          <div class="card-hd"><span data-i18n="webber_hd">🧭 Webber-Inspired Heuristic Profile (Unvalidated) &amp; Foci</span></div>
          <div id="res-webber"></div>
          <div id="res-foci" style="margin-top:12px;"></div>
          <div class="sub-txt" style="margin-top:10px;" data-i18n="webber_note">Note: The Webber-inspired heuristic index and built-in synthetic model illustrate software functionality only and do not replace clinical judgment.</div>
        </div>
      </div>
    </div>

    <!-- ==================== VIEW 1: LONGITUDINAL TRAJECTORY ==================== -->
    <div class="view" id="view1">
      <div class="card">
        <div class="card-hd">
          <span data-i18n="pat_list_hd">Pseudonymized Participants (Field-Level AES-256-GCM)</span>
          <button class="mini-pill" onclick="loadPatients()" data-i18n="refresh">Refresh</button>
        </div>
        <div id="pat-list" class="sub-txt" data-i18n="login_to_view">Sign in to view longitudinal follow-up records.</div>
      </div>

      <div class="card" id="traj-card" style="display:none;">
        <div class="card-hd">
          <span id="traj-hd" data-i18n="traj_hd">Longitudinal Trajectory</span>
          <button class="mini-pill" id="btn-new-visit" style="background:var(--brand); color:#fff; border-color:var(--brand);" onclick="startFollowupForSelected()" data-i18n="new_visit">+ New Visit</button>
        </div>
        <div id="traj-svg" style="margin-bottom:12px;"></div>
        <div id="traj-tbl"></div>
      </div>
    </div>

    <!-- ==================== VIEW 2: FEEDBACK & SECURITY ==================== -->
    <div class="view" id="view2">
      <div class="card">
        <div class="card-hd"><span data-i18n="fb_hd">💬 Usability Feedback</span></div>
        <div class="sub-txt" style="margin-bottom:10px;" data-i18n="fb_sub">Share workflow suggestions (do not include patient names, phone numbers, IDs, or emails).</div>
        <div class="star-bar" id="star-bar">
          <button class="star-btn on" onclick="setStars(1)">★</button>
          <button class="star-btn on" onclick="setStars(2)">★</button>
          <button class="star-btn on" onclick="setStars(3)">★</button>
          <button class="star-btn on" onclick="setStars(4)">★</button>
          <button class="star-btn" onclick="setStars(5)">★</button>
        </div>
        <div class="field-grp">
          <select id="fb-cat">
            <option value="Workflow Usability" data-i18n="fb_c1">Bedside workflow / usability</option>
            <option value="Scale Scoring" data-i18n="fb_c2">Scale checklists &amp; auto-scoring</option>
            <option value="Scenario Calculator" data-i18n="fb_c3">Model-input scenario display</option>
            <option value="Privacy & RBAC" data-i18n="fb_c4">Privacy &amp; access control</option>
          </select>
        </div>
        <div class="field-grp">
          <textarea id="fb-text" rows="3" data-i18n-ph="fb_ph" placeholder="Enter comments or suggestions..."></textarea>
        </div>
        <button class="btn btn-primary btn-full" onclick="submitFeedback()" data-i18n="fb_submit">📩 Submit Feedback</button>
        <div id="fb-history" style="margin-top:14px;"></div>
      </div>

      <div class="card">
        <div class="card-hd">
          <span data-i18n="sec_hd">🛡️ Local Encryption &amp; SHA-256 Hash Chain</span>
          <button class="mini-pill" onclick="openAccountSheet()" data-i18n="acct_btn">Account / Sign in</button>
        </div>
        <div id="audit-box" class="banner info"><span data-i18n="cur_acct_lbl">Current account:</span> <strong id="sec-role-txt" data-i18n="not_signed_in">Not signed in</strong>. <span data-i18n="audit_hint">Verify local hash-chain continuity (requires researcher or admin role).</span></div>
        <div class="seg-grid seg-2">
          <button class="btn btn-outline" onclick="verifyAuditChain()" data-i18n="btn_audit">🔗 Verify Hash Chain</button>
          <button class="btn btn-ghost" onclick="exportDeidDb()" data-i18n="btn_export">📤 Export CSV</button>
        </div>
      </div>

      <div class="card" style="background:#f8fafc;">
        <div class="card-hd"><span data-i18n="cli_hd">🔬 Research CLI Commands</span></div>
        <div class="sub-txt" data-i18n="cli_sub">Run nested CV benchmarking, logistic recalibration, batch QC, and audit checks from the CLI:</div>
        <div class="mono" style="background:#0f2942; color:#e2e8f0; padding:12px; border-radius:10px; margin-top:8px; line-height:1.6;">
          lifespacestroke init-admin --db clinical.db --username admin --password-stdin<br>
          lifespacestroke benchmark --out-dir ./results<br>
          lifespacestroke recalibrate --method logistic_recalibration<br>
          lifespacestroke verify-audit --db clinical.db
        </div>
      </div>
    </div>
  </div>

  <div class="wiz-footer" id="wiz-footer">
    <button class="btn btn-ghost" id="btn-prev" onclick="stepDelta(-1)" style="min-width:100px;" data-i18n="btn_prev">Back</button>
    <div class="live-pill" id="footer-lsa">LSA-C: --</div>
    <button class="btn btn-primary" id="btn-next" onclick="stepDelta(1)" style="min-width:124px;" data-i18n="btn_next">Next →</button>
  </div>

  <nav class="bottom-nav">
    <button class="bnav-item active" id="bn-0" onclick="switchView(0)"><span class="ico">📋</span><span data-i18n="nav_assess">Assess</span></button>
    <button class="bnav-item" id="bn-1" onclick="switchView(1)"><span class="ico">📈</span><span data-i18n="nav_traj">Trajectory</span></button>
    <button class="bnav-item" id="bn-2" onclick="switchView(2)"><span class="ico">💬</span><span data-i18n="nav_sec">Feedback</span></button>
  </nav>
</div>

<!-- SESSION LOCK OVERLAY -->
<div class="lock-overlay" id="lock-screen">
  <div class="lock-card">
    <div style="font-size:38px; margin-bottom:8px;">🔒</div>
    <h2 style="font-size:19px; color:var(--brand-dark); margin-bottom:8px;" data-i18n="lock_title">Session Locked</h2>
    <p class="sub-txt" style="margin-bottom:18px; line-height:1.5;" data-i18n="lock_sub">Loaded clinical records, form inputs, and credentials have been cleared from this screen. Sign in to resume.</p>
    <button class="btn btn-primary btn-full" onclick="openAccountSheet()" data-i18n="lock_unlock">🔐 Sign in to unlock</button>
  </div>
</div>

<!-- ACCOUNT / RBAC SHEET -->
<div class="modal-mask" id="acct-modal" onclick="if(event.target===this) closeAccountSheet()">
  <div class="sheet">
    <div class="card-hd" style="margin-bottom:6px;">
      <span data-i18n="modal_hd">🔐 Local Authentication (RBAC)</span>
      <button class="mini-pill" onclick="closeAccountSheet()" data-i18n="close">Close</button>
    </div>
    <div class="sub-txt" style="margin-bottom:12px;" data-i18n="modal_sub">PBKDF2-HMAC-SHA256 verification · 15-minute idle lock.</div>
    <div id="demo-role-box" style="display:none; margin-bottom:14px;">
      <div class="sub-txt" style="margin-bottom:6px; color:#92400e; font-weight:700;" data-i18n="demo_roles_lbl">Demo mode only — one-tap synthetic accounts:</div>
      <div class="seg-grid seg-3">
        <div class="tap-btn" onclick="quickLogin('nurse_demo','Nurse#2026!')" data-i18n-html="role_nurse_btn">👩‍⚕️ Nurse<small>Assess · Save</small></div>
        <div class="tap-btn" onclick="quickLogin('researcher_demo','Research#2026!')" data-i18n-html="role_res_btn">🔬 Researcher<small>Export · Audit</small></div>
        <div class="tap-btn" onclick="quickLogin('admin_demo','Admin#2026!')" data-i18n-html="role_adm_btn">🛡️ Admin<small>Full Access</small></div>
      </div>
    </div>
    <div class="seg-grid seg-2" style="margin-bottom:12px;">
      <input type="text" id="login-u" value="" data-i18n-ph="user_ph" placeholder="Username">
      <input type="password" id="login-p" value="" data-i18n-ph="pass_ph" placeholder="Password">
    </div>
    <div class="seg-grid seg-2">
      <button class="btn btn-primary" onclick="doLogin()" data-i18n="btn_login">Sign in</button>
      <button class="btn btn-danger" onclick="logoutNow()" data-i18n="btn_logout">Lock &amp; Sign out</button>
    </div>
  </div>
</div>

<div id="toast"></div>

<script>
let TOKEN = null, USER = null, DEMO_MODE = false, CUR_VIEW = 0, CUR_STEP = 0, IDLE_SEC = 900, IDLE_INT = null;
let SELECTED_ID = null, LAST_TRAJ = null, STAR_VAL = 4, LANG = 'en';
let ACTIVE_STUDY_ID = 'IMMU-2026-004', FORM_DIRTY = false, CTX_GEN = 0, EVAL_SEQ = 0, SIM_SEQ = 0, TRAJ_SEQ = 0;
let SESSION_GEN = 0, LOCKED = false, LOGIN_SEQ = 0, PAT_SEQ = 0, FB_SEQ = 0, PRINT_WINDOWS = [];
let BI_MANUAL = false, GDS_MANUAL = false;

const I18N = {
  en: {
    page_title: 'LifeSpace-Stroke · Bedside Follow-Up Workbench',
    app_title: 'LifeSpace Follow-Up', not_signed_in: 'Sign in',
    demo_banner: '⚠️ SYNTHETIC DEMO MODE — Functional demonstration only; do not enter real patient data or expose to clinical networks.',
    step0: '1. Intake', step1: '2. Scales', step2: '3. Life-Space', step3: '4. Summary',
    pii_notice: '🛡️ <strong>Pseudonymized intake:</strong> Enter a study ID only (no name, phone, national ID, address, or MRN).',
    test_pii: 'Test ID check', intake_card: 'Participant Follow-Up Intake', load_existing: 'Load existing →',
    study_id_lbl: 'Study ID (ASCII letters, digits, hyphens only)', study_id_ph: 'e.g., IMMU-2026-004',
    visit_date_lbl: 'Visit date', visit_label_lbl: 'Visit milestone',
    vl_base: 'Baseline', vl_1m: '1-Month Follow-up', vl_3m: '3-Month Follow-up', vl_6m: '6-Month Follow-up', vl_comm: 'Community Visit',
    sex_lbl: 'Sex', sex_male: '👨 Male', sex_female: '👩 Female',
    edu_lbl: 'Education (sets MMSE cognitive cutoff)',
    edu_illit: 'No formal<small>MMSE ≤17</small>', edu_prim: 'Primary<small>MMSE ≤20</small>', edu_sec: 'Secondary+<small>MMSE ≤24</small>',
    env_lbl: 'Home environment & fall history (multi-select)',
    chip_stairs: '🪜 Walk-up stairs', chip_rural: '🌾 Rural / suburban', chip_device: '🦯 Assistive device', chip_fall: '⚠️ Fall in past year',
    baseline_card: 'Clinical Baseline Variables',
    age_lbl: 'Age', age_sub: 'Years (60–100)', nihss_lbl: 'Admission NIHSS', nihss_sub: 'Stroke severity (0–42)',
    comorb_lbl: 'Comorbidity count', comorb_sub: 'Hypertension, diabetes, AF, etc.',
    income_lbl: 'Monthly household income', income_sub: 'CNY (step 500)',
    bmi_lbl: 'BMI (kg/m², optional)', dur_lbl: 'Stroke duration (months, optional)', opt_ph: 'Leave blank if unmeasured',
    scale_lang_note: '',
    tug_hd: '① Timed Up-and-Go (TUG)', tug_cut: '≥15 s indicates mobility impairment',
    tug_high: '⚠️ Mobility impairment / fall risk (≥15 s)', tug_ok: '✅ Functional mobility intact (<15 s)',
    watch_start: '⏱ Start timer', watch_stop: '⏹ Stop', watch_reset: '⏱ Retest',
    tug_adj: 'Manual adjustment', tug_step: '±0.5 s per tap',
    bi_hd: '② Barthel Index (BI, 0–100)', bi_chk: 'Item checklist ▾', bi_tot: 'BI Total', bi_sub: 'Lower = higher ADL dependence',
    gds_hd: '③ Geriatric Depression Scale (GDS-15, 0–15)', gds_chk: '15-item auto-reverse ▾', gds_tot: 'GDS-15 Total', gds_sub: '≥5 flags depressive symptoms',
    mfes_hd: '④ MFES Falls Efficacy (<8.0 = fear of falling)', mfes_split: 'Indoor vs. outdoor split',
    mfes_in_lbl: 'Indoor mean (items 1–10)', mfes_in_sub: 'Home confidence (0–10)',
    mfes_out_lbl: 'Outdoor mean (items 11–14)', mfes_out_sub: 'Community / street confidence (0–10)',
    mmse_ssrs_hd: '⑤ MMSE Cognition & ⑥ SSRS Social Support', mmse_lbl: 'MMSE Total (0–30)',
    mmse_illit: 'No formal education cutoff: ≤17', mmse_prim: 'Primary education cutoff: ≤20', mmse_sec: 'Secondary+ education cutoff: ≤24',
    ssrs_lbl: 'SSRS Total (12–66)', ssrs_sub: '≤22 indicates low social support',
    lsa_banner: '📍 Record each life-space zone reached in the <strong>past 4 weeks</strong>, with weekly frequency and independence.',
    lsa_yes: '✅ Reached', lsa_no: 'Not reached', lsa_freq_q: 'How often per week?', lsa_ind_q: 'Level of independence?',
    yes: 'Yes', no: 'No',
    summary_hd: 'Assessment Summary', lsa_score_lbl: 'LSA-C Total Score', model_prob_lbl: 'Modeled Restriction Prob.',
    btn_save: '🔒 Save to SQLite', btn_print: '🖨️ Printable Sheet',
    scen_hd: '📊 Model-Input Scenario Calculator (Non-Causal)',
    scen_desc: 'Shows modeled probability change (Δ modeled risk) when altering input values; does not estimate causal treatment effects.',
    sl_tug: 'Scenario TUG (s)', sl_bi: 'Scenario Barthel Index', sl_mfes: 'Scenario MFES', sl_gds: 'Scenario GDS-15', sl_ssrs: 'Scenario SSRS',
    calculating: 'Calculating...', scen_th1: 'Preset Input Scenario', scen_th2: 'Modeled Prob.', scen_th3: 'Δ Modeled Risk',
    scen_banner_pre: 'Modeled probability under custom inputs:', scen_noncausal: 'non-causal',
    webber_hd: '🧭 Webber-Inspired Heuristic Profile (Unvalidated) & Foci',
    webber_note: 'Note: The Webber-inspired heuristic index and built-in synthetic model illustrate software functionality only and do not replace clinical judgment.',
    na_data: 'Insufficient data (N/A)',
    dom_physical: 'Physical', dom_cognitive: 'Cognitive', dom_psychological: 'Psychological', dom_social: 'Social', dom_env: 'Env / Financial',
    pat_list_hd: 'Pseudonymized Participants (Field-Level AES-256-GCM)', refresh: 'Refresh',
    login_to_view: 'Sign in to view longitudinal follow-up records.', no_patients: 'No saved participants yet. Complete an assessment in Step 1–4.',
    traj_hd: 'Longitudinal Trajectory', new_visit: '+ New Visit', traj_visits: 'visits', traj_net: 'net', traj_cut: 'Restricted LSA=60',
    tbl_date: 'Date', tbl_lsa: 'LSA', tbl_delta: 'ΔLSA', tbl_status: 'Status', tbl_risk: 'Prob.', tbl_base: 'Baseline',
    al_red: 'Major decline (Δ≤-10)', al_amber: 'Mild decline (Δ≤-5)', al_green: 'Improved (Δ≥+5)', al_info: 'Baseline / Stable',
    fb_hd: '💬 Usability Feedback', fb_sub: 'Share workflow suggestions (do not include patient names, phone numbers, IDs, or emails).',
    fb_c1: 'Bedside workflow / usability', fb_c2: 'Scale checklists & auto-scoring', fb_c3: 'Model-input scenario display', fb_c4: 'Privacy & access control',
    fb_ph: 'Enter comments or suggestions...', fb_submit: '📩 Submit Feedback', fb_empty: 'No feedback submitted yet.',
    sec_hd: '🛡️ Local Encryption & SHA-256 Hash Chain', acct_btn: 'Account / Sign in',
    cur_acct_lbl: 'Current account:', audit_hint: 'Verify local hash-chain continuity (requires researcher or admin role).',
    btn_audit: '🔗 Verify Hash Chain', btn_export: '📤 Export CSV',
    cli_hd: '🔬 Research CLI Commands', cli_sub: 'Run nested CV benchmarking, logistic recalibration, batch QC, and audit checks from the CLI:',
    btn_prev: 'Back', btn_next: 'Next →', btn_review: 'Summary →', btn_save_short: '🔒 Save Visit',
    nav_assess: 'Assess', nav_traj: 'Trajectory', nav_sec: 'Feedback',
    modal_hd: '🔐 Local Authentication (RBAC)', close: 'Close',
    modal_sub: 'PBKDF2-HMAC-SHA256 verification · 15-minute idle lock.',
    demo_roles_lbl: 'Demo mode only — one-tap synthetic accounts:',
    role_nurse_btn: '👩‍⚕️ Nurse<small>Assess · Save</small>', role_res_btn: '🔬 Researcher<small>Export · Audit</small>', role_adm_btn: '🛡️ Admin<small>Full Access</small>',
    role_nurse: '👩‍⚕️ Nurse', role_researcher: '🔬 Researcher', role_admin: '🛡️ Admin',
    user_ph: 'Username', pass_ph: 'Password', btn_login: 'Sign in', btn_logout: 'Lock & Sign out',
    toast_login_fail: 'Sign-in failed', toast_signed_in: 'Signed in as', toast_idle: 'Signed out after 15 min idle',
    toast_signed_out: 'Session locked and signed out', toast_need_login: 'Please sign in before saving',
    toast_pii_ok: '🛡️ Direct-identifier check blocked test payload (HTTP 400)', toast_pii_blocked: '🛡️ Direct identifier pattern blocked',
    toast_fb_empty: 'Please enter feedback text first', toast_fb_ok: '✅ Feedback saved',
    toast_fb_pii: '🛡️ Blocked: identifier pattern detected in comment', toast_export_ok: '✅ De-identified CSV exported',
    toast_export_deny: 'Export denied (requires researcher/admin)', toast_loaded_pat: 'Loaded demographics; scales reset for new visit',
    audit_deny: '⛔ Access denied: researcher or admin role required.',
    audit_ok: '✅ Local SHA-256 hash chain verified', audit_fail: '🚨 Audit chain break detected',
    save_ok_base: '✅ Saved with field-level AES-256-GCM', save_ok_fu: '✅ Saved · ΔLSA vs prior',
    pii_banner_block: '🛡️ Identifier screening blocked restricted field/pattern',
    sc_tug: 'Single input: TUG −3 s', sc_bi: 'Single input: BI +10', sc_mfes: 'Single input: MFES +2.0',
    sc_gds: 'Single input: GDS-15 → 3', sc_ssrs: 'Single input: SSRS +10', sc_comb: 'Combined inputs (TUG/BI/MFES/GDS/SSRS)',
    new_participant: '+ New', confirm_switch_id: 'Changing Study ID will clear current scales and start a clean record for the new participant. Continue?',
    lock_title: 'Session Locked', lock_sub: 'Loaded clinical records, form inputs, and credentials have been cleared from this screen. Sign in to resume.',
    lock_unlock: '🔐 Sign in to unlock', loading_traj: 'Loading trajectory...',
  },
  zh: {
    page_title: 'LifeSpace-Stroke · 床旁随访平板端',
    app_title: 'LifeSpace 床旁随访', not_signed_in: '未登录',
    demo_banner: '⚠️ 合成数据演示模式（SYNTHETIC DEMO MODE）— 仅供功能演示，严禁录入真实患者信息或暴露至院内/公网',
    step0: '1. 基本信息', step1: '2. 临床量表', step2: '3. 生活空间', step3: '4. 结论与情景',
    pii_notice: '🛡️ <strong>伪匿名录入：</strong>仅填研究编号（严禁姓名、手机号、身份证号、住址或住院号）',
    test_pii: '测试标识符拦截', intake_card: '患者随访建档信息', load_existing: '调入老患者 →',
    study_id_lbl: '研究编号（仅限 ASCII 字母/数字/连字符）', study_id_ph: '例如 IMMU-2026-004',
    visit_date_lbl: '随访日期', visit_label_lbl: '随访节点',
    vl_base: '基线评估', vl_1m: '出院 1 个月', vl_3m: '出院 3 个月', vl_6m: '出院 6 个月', vl_comm: '社区入户',
    sex_lbl: '性别', sex_male: '👨 男性', sex_female: '👩 女性',
    edu_lbl: '受教育程度（自动联动 MMSE 认知截断值）',
    edu_illit: '文盲<small>MMSE ≤17</small>', edu_prim: '小学<small>MMSE ≤20</small>', edu_sec: '中学及以上<small>MMSE ≤24</small>',
    env_lbl: '居家环境与安全史（可多选）',
    chip_stairs: '🪜 无电梯步梯', chip_rural: '🌾 农村/郊区', chip_device: '🦯 使用助行器具', chip_fall: '⚠️ 近1年有跌倒史',
    baseline_card: '关键临床基线数值',
    age_lbl: '年龄', age_sub: '岁（60–100）', nihss_lbl: '入院 NIHSS 评分', nihss_sub: '卒中神经缺损程度',
    comorb_lbl: '慢性合并症数量', comorb_sub: '高血压/糖尿病/房颤等',
    income_lbl: '家庭月收入', income_sub: '元（步长 500）',
    bmi_lbl: 'BMI (kg/m²，未测可留空)', dur_lbl: '卒中病程（月，未测可留空）', opt_ph: '留空记为缺失',
    scale_lang_note: '',
    tug_hd: '① TUG 计时起立-行走测试', tug_cut: '≥15 秒提示高危',
    tug_high: '⚠️ 活动能力下降 / 高跌倒风险（≥15s）', tug_ok: '✅ 步态转移正常（<15s）',
    watch_start: '⏱ 开始秒表', watch_stop: '⏹ 停表', watch_reset: '⏱ 重测',
    tug_adj: '手动微调秒数', tug_step: '每次 ±0.5 秒',
    bi_hd: '② Barthel 日常生活能力 (0–100)', bi_chk: '逐题点选 ▾', bi_tot: 'BI 总分', bi_sub: '越低越依赖照护',
    gds_hd: '③ GDS-15 老年抑郁筛查 (0–15)', gds_chk: '15题自动反向计分 ▾', gds_tot: 'GDS-15 总分', gds_sub: '≥5 分提示抑郁症状',
    mfes_hd: '④ MFES 跌倒效能（<8.0 为跌倒恐惧）', mfes_split: '分离室内外信心',
    mfes_in_lbl: '室内 1–10 题均分', mfes_in_sub: '居家活动信心 (0–10)',
    mfes_out_lbl: '室外 11–14 题均分', mfes_out_sub: '出门/过马路信心 (0–10)',
    mmse_ssrs_hd: '⑤ MMSE 认知 & ⑥ SSRS 社会支持', mmse_lbl: 'MMSE 认知总分 (0–30)',
    mmse_illit: '文盲截断值：≤17 分障碍', mmse_prim: '小学截断值：≤20 分障碍', mmse_sec: '中学+截断值：≤24 分障碍',
    ssrs_lbl: 'SSRS 社会支持总分 (12–66)', ssrs_sub: '≤22 分为低社会支持',
    lsa_banner: '📍 请逐圈询问患者<strong>过去 4 周内</strong>到达的生活空间，点亮对应圈层并选择频次与独立性。',
    lsa_yes: '✅ 去过', lsa_no: '未去过', lsa_freq_q: '每周去几次？', lsa_ind_q: '独立性如何？',
    yes: '是', no: '否',
    summary_hd: '评估汇总', lsa_score_lbl: 'LSA-C 生活空间总分', model_prob_lbl: '模型预测受限概率',
    btn_save: '🔒 加密存入纵向库', btn_print: '🖨️ 打印随访单',
    scen_hd: '📊 模型输入情景分析（非因果疗效估计）',
    scen_desc: '仅演示修改模型输入变量后，当前预测方程输出概率的数学变化（Δ 模型概率），不代表临床因果干预效果。',
    sl_tug: '情景 TUG 步态（秒）', sl_bi: '情景 Barthel 指数', sl_mfes: '情景 MFES 跌倒效能', sl_gds: '情景 GDS-15 抑郁', sl_ssrs: '情景 SSRS 社会支持',
    calculating: '计算中...', scen_th1: '预设输入情景', scen_th2: '情景预测概率', scen_th3: 'Δ 模型风险',
    scen_banner_pre: '自定义输入情景下的模型预测概率：', scen_noncausal: '非因果疗效',
    webber_hd: '🧭 Webber 启发式五维短板（未验证规则）与护理提示',
    webber_note: '说明：Webber 启发式指数与内置合成模型仅用于软件功能演示与研究随访辅助，未经临床外部验证，不替代医师诊断。',
    na_data: '资料不足 (N/A)',
    dom_physical: '身体机能', dom_cognitive: '认知功能', dom_psychological: '心理情绪', dom_social: '社会支持', dom_env: '环境经济',
    pat_list_hd: '已建档伪匿名患者（字段级 AES-256-GCM 加密）', refresh: '刷新',
    login_to_view: '请先登录后查看纵向随访记录。', no_patients: '暂无已建档患者，请在第 1 页完成评估并保存。',
    traj_hd: '纵向轨迹', new_visit: '+ 新增随访', traj_visits: '次随访', traj_net: '净变', traj_cut: '受限线 LSA=60',
    tbl_date: '日期', tbl_lsa: 'LSA', tbl_delta: 'ΔLSA', tbl_status: '状态', tbl_risk: '风险', tbl_base: '基线',
    al_red: '显著下降预警 (Δ≤-10)', al_amber: '轻度下降提醒 (Δ≤-5)', al_green: '功能回升 (Δ≥+5)', al_info: '基线/稳定',
    fb_hd: '💬 使用体验与改进建议箱', fb_sub: '欢迎提交操作建议（请勿在反馈中填写患者姓名、电话、身份证号或邮箱）。',
    fb_c1: '床旁操作效率 / 界面易用性', fb_c2: '量表点选与自动计分', fb_c3: '模型输入情景展示', fb_c4: '隐私保护与权限管理',
    fb_ph: '请输入您的意见或改进建议...', fb_submit: '📩 提交建议', fb_empty: '暂无已提交反馈。',
    sec_hd: '🛡️ 本地加密与 SHA-256 哈希链校验', acct_btn: '账号/登录',
    cur_acct_lbl: '当前账号：', audit_hint: '点击下方按钮校验本地审计链（需科研或管理员权限）。',
    btn_audit: '🔗 校验哈希链', btn_export: '📤 导出脱敏 CSV',
    cli_hd: '🔬 科研级 CLI 命令', cli_sub: '嵌套 CV 基准对比、Logistic 再校准、批量质控与审计链校验均通过 CLI 执行：',
    btn_prev: '上一步', btn_next: '下一步 →', btn_review: '查看结论 →', btn_save_short: '🔒 加密保存',
    nav_assess: '床旁评估', nav_traj: '随访轨迹', nav_sec: '反馈与安全',
    modal_hd: '🔐 院内本地身份认证（RBAC）', close: '关闭',
    modal_sub: 'PBKDF2-HMAC-SHA256 校验 · 空闲 15 分钟自动锁屏。',
    demo_roles_lbl: '仅演示模式可见 — 一键切换合成演示角色：',
    role_nurse_btn: '👩‍⚕️ 随访护士<small>评估·入库·反馈</small>', role_res_btn: '🔬 科研人员<small>脱敏导出·审计</small>', role_adm_btn: '🛡️ 管理员<small>全权限·审计链</small>',
    role_nurse: '👩‍⚕️ 随访护士', role_researcher: '🔬 科研人员', role_admin: '🛡️ 管理员',
    user_ph: '用户名', pass_ph: '密码', btn_login: '登录', btn_logout: '锁屏退出',
    toast_login_fail: '登录失败', toast_signed_in: '已登录', toast_idle: '空闲满 15 分钟已自动锁屏',
    toast_signed_out: '已安全锁屏退出', toast_need_login: '请先登录随访账号后再加密入库',
    toast_pii_ok: '🛡️ 拦截测试成功 (HTTP 400)：已阻断含姓名/手机号的写入', toast_pii_blocked: '🛡️ 已阻断疑似个人标识符写入',
    toast_fb_empty: '请先输入建议内容', toast_fb_ok: '✅ 建议已保存',
    toast_fb_pii: '🛡️ 拦截：建议文本中检测到疑似手机/身份证/邮箱！', toast_export_ok: '✅ 已导出脱敏队列 CSV',
    toast_export_deny: '导出被拒（需科研或管理员权限）', toast_loaded_pat: '已载入人口学信息，量表已清空重置',
    audit_deny: '⛔ 权限不足：请切换至科研或管理员角色后核验。',
    audit_ok: '✅ 本地哈希链校验通过', audit_fail: '🚨 检测到审计链断裂',
    save_ok_base: '✅ 已通过字段级 AES-256-GCM 加密建档', save_ok_fu: '✅ 已加密入库 · 较上次 ΔLSA',
    pii_banner_block: '🛡️ 标识符筛查已拦截受限字段或模式',
    sc_tug: '单变量情景：TUG −3 s', sc_bi: '单变量情景：BI +10', sc_mfes: '单变量情景：MFES +2.0',
    sc_gds: '单变量情景：GDS-15 → 3', sc_ssrs: '单变量情景：SSRS +10', sc_comb: '联合输入情景（TUG/BI/MFES/GDS-15/SSRS）',
    new_participant: '+ 新建患者', confirm_switch_id: '修改研究编号将清空当前量表与结果，为新患者开启空白记录。是否继续？',
    lock_title: '会话已锁定', lock_sub: '本屏幕已清空全部已加载的患者记录、表单内容与登录凭据。请重新登录继续操作。',
    lock_unlock: '🔐 重新登录解锁', loading_traj: '正在加载轨迹...',
  },
  fr: {
    page_title: 'LifeSpace-Stroke · Suivi clinique',
    app_title: 'LifeSpace Suivi', not_signed_in: 'Connexion',
    demo_banner: '⚠️ MODE DÉMO SYNTHÉTIQUE — Démonstration logicielle uniquement ; ne pas saisir de données réelles.',
    step0: '1. Profil', step1: '2. Échelles', step2: '3. Espace de vie', step3: '4. Synthèse',
    pii_notice: '🛡️ <strong>Saisie pseudonymisée :</strong> Indiquez uniquement un code d’étude (aucun nom, téléphone, identifiant ou adresse).',
    test_pii: 'Tester filtre ID', intake_card: 'Fiche de suivi du participant', load_existing: 'Charger dossier →',
    study_id_lbl: 'Code d’étude (ASCII : lettres, chiffres, tirets)', study_id_ph: 'ex. IMMU-2026-004',
    visit_date_lbl: 'Date de visite', visit_label_lbl: 'Étape de suivi',
    vl_base: 'Initiale', vl_1m: 'Suivi 1 mois', vl_3m: 'Suivi 3 mois', vl_6m: 'Suivi 6 mois', vl_comm: 'Visite domicile',
    sex_lbl: 'Sexe', sex_male: '👨 Homme', sex_female: '👩 Femme',
    edu_lbl: 'Niveau d’études (seuil MMSE automatique)',
    edu_illit: 'Sans scolarité<small>MMSE ≤17</small>', edu_prim: 'Primaire<small>MMSE ≤20</small>', edu_sec: 'Secondaire+<small>MMSE ≤24</small>',
    env_lbl: 'Domicile et antécédent de chute',
    chip_stairs: '🪜 Escaliers sans ascenseur', chip_rural: '🌾 Rural / périurbain', chip_device: '🦯 Aide à la marche', chip_fall: '⚠️ Chute (<12 mois)',
    baseline_card: 'Variables cliniques initiales',
    age_lbl: 'Âge', age_sub: 'Ans (60–100)', nihss_lbl: 'Score NIHSS initial', nihss_sub: 'Sévérité AVC (0–42)',
    comorb_lbl: 'Comorbidités', comorb_sub: 'HTA, diabète, FA, etc.',
    income_lbl: 'Revenu mensuel du foyer', income_sub: 'CNY (pas de 500)',
    bmi_lbl: 'IMC (kg/m², optionnel)', dur_lbl: 'Ancienneté AVC (mois, optionnel)', opt_ph: 'Laisser vide si non mesuré',
    scale_lang_note: 'ℹ️ Interface en français ; les items cliniques standardisés (BI, GDS-15, LSA-C) restent affichés en anglais pour éviter toute traduction non validée.',
    tug_hd: '① Test Timed Up-and-Go (TUG)', tug_cut: '≥15 s : risque de chute',
    tug_high: '⚠️ Mobilité réduite / risque de chute (≥15 s)', tug_ok: '✅ Mobilité fonctionnelle (<15 s)',
    watch_start: '⏱ Démarrer', watch_stop: '⏹ Arrêter', watch_reset: '⏱ Relancer',
    tug_adj: 'Ajustement manuel', tug_step: '±0,5 s par clic',
    bi_hd: '② Indice de Barthel (BI, 0–100)', bi_chk: 'Liste des items ▾', bi_tot: 'Score BI', bi_sub: 'Plus bas = plus dépendant',
    gds_hd: '③ Échelle de dépression GDS-15 (0–15)', gds_chk: '15 items (inversion auto) ▾', gds_tot: 'Score GDS-15', gds_sub: '≥5 : symptômes dépressifs',
    mfes_hd: '④ MFES Efficacité antichute (<8,0)', mfes_split: 'Intérieur / extérieur',
    mfes_in_lbl: 'Moyenne intérieure (1–10)', mfes_in_sub: 'Confiance à domicile (0–10)',
    mfes_out_lbl: 'Moyenne extérieure (11–14)', mfes_out_sub: 'Confiance en extérieur (0–10)',
    mmse_ssrs_hd: '⑤ MMSE Cognition & ⑥ SSRS Soutien social', mmse_lbl: 'Score MMSE (0–30)',
    mmse_illit: 'Seuil sans scolarité : ≤17', mmse_prim: 'Seuil primaire : ≤20', mmse_sec: 'Seuil secondaire+ : ≤24',
    ssrs_lbl: 'Score SSRS (12–66)', ssrs_sub: '≤22 : faible soutien social',
    lsa_banner: '📍 Indiquez chaque zone atteinte au cours des <strong>4 dernières semaines</strong>, sa fréquence et son autonomie.',
    lsa_yes: '✅ Atteinte', lsa_no: 'Non atteinte', lsa_freq_q: 'Fréquence hebdomadaire ?', lsa_ind_q: 'Autonomie ?',
    yes: 'Oui', no: 'Non',
    summary_hd: 'Synthèse de l’évaluation', lsa_score_lbl: 'Score total LSA-C', model_prob_lbl: 'Probabilité modélisée',
    btn_save: '🔒 Enregistrer (SQLite)', btn_print: '🖨️ Fiche imprimable',
    scen_hd: '📊 Scénarios d’entrées du modèle (Non causal)',
    scen_desc: 'Affiche la variation mathématique (Δ risque modélisé) selon les entrées ; n’estime pas un effet causal.',
    sl_tug: 'Scénario TUG (s)', sl_bi: 'Scénario Barthel', sl_mfes: 'Scénario MFES', sl_gds: 'Scénario GDS-15', sl_ssrs: 'Scénario SSRS',
    calculating: 'Calcul en cours...', scen_th1: 'Scénario d’entrée', scen_th2: 'Prob. modélisée', scen_th3: 'Δ Risque',
    scen_banner_pre: 'Probabilité sous entrées personnalisées :', scen_noncausal: 'non causal',
    webber_hd: '🧭 Profil heuristique de Webber (non validé)',
    webber_note: 'Remarque : l’indice heuristique et le modèle synthétique servent à la démonstration logicielle uniquement.',
    na_data: 'Données insuffisantes (N/A)',
    dom_physical: 'Physique', dom_cognitive: 'Cognitif', dom_psychological: 'Psychologique', dom_social: 'Social', dom_env: 'Env. / Financier',
    pat_list_hd: 'Participants pseudonymisés (AES-256-GCM)', refresh: 'Actualiser',
    login_to_view: 'Connectez-vous pour consulter le suivi longitudinal.', no_patients: 'Aucun participant enregistré.',
    traj_hd: 'Trajectoire longitudinale', new_visit: '+ Nouvelle visite', traj_visits: 'visites', traj_net: 'net', traj_cut: 'Seuil LSA=60',
    tbl_date: 'Date', tbl_lsa: 'LSA', tbl_delta: 'ΔLSA', tbl_status: 'Statut', tbl_risk: 'Prob.', tbl_base: 'Initiale',
    al_red: 'Baisse marquée (Δ≤-10)', al_amber: 'Baisse modérée (Δ≤-5)', al_green: 'Amélioration (Δ≥+5)', al_info: 'Initial / Stable',
    fb_hd: '💬 Retours d’utilisation', fb_sub: 'Partagez vos suggestions (sans aucune donnée personnelle).',
    fb_c1: 'Ergonomie / flux clinique', fb_c2: 'Échelles et calcul', fb_c3: 'Scénarios d’entrée', fb_c4: 'Confidentialité / accès',
    fb_ph: 'Saisissez vos remarques...', fb_submit: '📩 Envoyer', fb_empty: 'Aucun retour enregistré.',
    sec_hd: '🛡️ Chiffrement local & chaîne SHA-256', acct_btn: 'Compte / Connexion',
    cur_acct_lbl: 'Compte actif :', audit_hint: 'Vérifier la continuité locale de la chaîne d’audit (chercheur/admin).',
    btn_audit: '🔗 Vérifier chaîne', btn_export: '📤 Exporter CSV',
    cli_hd: '🔬 Commandes CLI recherche', cli_sub: 'Validation croisée imbriquée, recalibration et audit via CLI :',
    btn_prev: 'Retour', btn_next: 'Suivant →', btn_review: 'Synthèse →', btn_save_short: '🔒 Enregistrer',
    nav_assess: 'Évaluer', nav_traj: 'Trajectoire', nav_sec: 'Sécurité',
    modal_hd: '🔐 Authentification locale (RBAC)', close: 'Fermer',
    modal_sub: 'PBKDF2-HMAC-SHA256 · Verrouillage auto après 15 min.',
    demo_roles_lbl: 'Mode démo uniquement — comptes synthétiques :',
    role_nurse_btn: '👩‍⚕️ Infirmier<small>Évaluer · Sauver</small>', role_res_btn: '🔬 Chercheur<small>Export · Audit</small>', role_adm_btn: '🛡️ Admin<small>Accès complet</small>',
    role_nurse: '👩‍⚕️ Infirmier', role_researcher: '🔬 Chercheur', role_admin: '🛡️ Admin',
    user_ph: 'Identifiant', pass_ph: 'Mot de passe', btn_login: 'Connexion', btn_logout: 'Déconnexion',
    toast_login_fail: 'Échec de connexion', toast_signed_in: 'Connecté', toast_idle: 'Session expirée (15 min)',
    toast_signed_out: 'Session verrouillée', toast_need_login: 'Veuillez vous connecter d’abord',
    toast_pii_ok: '🛡️ Test d’interception réussi (HTTP 400)', toast_pii_blocked: '🛡️ Identifiant direct bloqué',
    toast_fb_empty: 'Veuillez saisir un commentaire', toast_fb_ok: '✅ Retour enregistré',
    toast_fb_pii: '🛡️ Bloqué : motif d’identifiant détecté', toast_export_ok: '✅ CSV exporté',
    toast_export_deny: 'Export refusé (chercheur/admin requis)', toast_loaded_pat: 'Profil chargé ; échelles réinitialisées',
    audit_deny: '⛔ Accès refusé : rôle chercheur ou admin requis.',
    audit_ok: '✅ Chaîne SHA-256 locale vérifiée', audit_fail: '🚨 Rupture détectée',
    save_ok_base: '✅ Enregistré (AES-256-GCM)', save_ok_fu: '✅ Enregistré · ΔLSA',
    pii_banner_block: '🛡️ Champ ou motif identifiant bloqué',
    sc_tug: 'Entrée unique : TUG −3 s', sc_bi: 'Entrée unique : BI +10', sc_mfes: 'Entrée unique : MFES +2.0',
    sc_gds: 'Entrée unique : GDS-15 → 3', sc_ssrs: 'Entrée unique : SSRS +10', sc_comb: 'Combiné (TUG/BI/MFES/GDS/SSRS)',
    new_participant: '+ Nouveau', confirm_switch_id: 'Changer le code d’étude effacera les échelles actuelles pour démarrer un dossier vierge. Continuer ?',
    lock_title: 'Session verrouillée', lock_sub: 'Les données cliniques affichées et les identifiants ont été effacés de cet écran. Connectez-vous pour continuer.',
    lock_unlock: '🔐 Se connecter', loading_traj: 'Chargement...',
  },
  de: {
    page_title: 'LifeSpace-Stroke · Klinische Verlaufskontrolle',
    app_title: 'LifeSpace Verlauf', not_signed_in: 'Anmelden',
    demo_banner: '⚠️ SYNTHETISCHER DEMO-MODUS — Nur Funktionsdemo; keine echten Patientendaten eingeben.',
    step0: '1. Basis', step1: '2. Skalen', step2: '3. Lebensraum', step3: '4. Ergebnis',
    pii_notice: '🛡️ <strong>Pseudonymisierte Erfassung:</strong> Nur Studien-ID eingeben (kein Name, Telefon, Ausweis oder Adresse).',
    test_pii: 'ID-Filter testen', intake_card: 'Verlaufsaufnahme', load_existing: 'Bestand laden →',
    study_id_lbl: 'Studien-ID (nur ASCII-Zeichen/Ziffern/Bindestrich)', study_id_ph: 'z. B. IMMU-2026-004',
    visit_date_lbl: 'Besuchsdatum', visit_label_lbl: 'Erhebungszeitpunkt',
    vl_base: 'Baseline', vl_1m: '1-Monats-Verlauf', vl_3m: '3-Monats-Verlauf', vl_6m: '6-Monats-Verlauf', vl_comm: 'Hausbesuch',
    sex_lbl: 'Geschlecht', sex_male: '👨 Männlich', sex_female: '👩 Weiblich',
    edu_lbl: 'Bildung (setzt MMSE-Cut-off)',
    edu_illit: 'Keine Schule<small>MMSE ≤17</small>', edu_prim: 'Grundschule<small>MMSE ≤20</small>', edu_sec: 'Sekundar+<small>MMSE ≤24</small>',
    env_lbl: 'Wohnumfeld & Sturzanamnese',
    chip_stairs: '🪜 Treppen ohne Aufzug', chip_rural: '🌾 Ländlich / Vorort', chip_device: '🦯 Gehhilfe', chip_fall: '⚠️ Sturz (<12 Mon.)',
    baseline_card: 'Klinische Ausgangswerte',
    age_lbl: 'Alter', age_sub: 'Jahre (60–100)', nihss_lbl: 'Aufnahme-NIHSS', nihss_sub: 'Schlaganfallschwere (0–42)',
    comorb_lbl: 'Komorbiditäten', comorb_sub: 'Hypertonie, Diabetes, VHF usw.',
    income_lbl: 'Monatl. Haushaltseinkommen', income_sub: 'CNY (Schritt 500)',
    bmi_lbl: 'BMI (kg/m², optional)', dur_lbl: 'Dauer seit Schlaganfall (Mon., opt.)', opt_ph: 'Bei fehlendem Wert leer lassen',
    scale_lang_note: 'ℹ️ Oberfläche auf Deutsch; standardisierte Skalen-Items (BI, GDS-15, LSA-C) erscheinen auf Englisch ohne unvalidierte Übersetzung.',
    tug_hd: '① Timed Up-and-Go (TUG)', tug_cut: '≥15 s: Mobilitätseinschränkung',
    tug_high: '⚠️ Eingeschränkte Mobilität / Sturzrisiko (≥15 s)', tug_ok: '✅ Unauffällige Mobilität (<15 s)',
    watch_start: '⏱ Stoppuhr', watch_stop: '⏹ Stopp', watch_reset: '⏱ Neu messen',
    tug_adj: 'Manuell anpassen', tug_step: '±0,5 s pro Tipp',
    bi_hd: '② Barthel-Index (BI, 0–100)', bi_chk: 'Einzelpunkte ▾', bi_tot: 'BI Gesamt', bi_sub: 'Niedriger = höherer Pflegebedarf',
    gds_hd: '③ Geriatrische Depressionsskala (GDS-15)', gds_chk: '15 Items (Auto-Umkehr) ▾', gds_tot: 'GDS-15 Gesamt', gds_sub: '≥5: Hinweis auf Depression',
    mfes_hd: '④ MFES Sturzangst (<8,0)', mfes_split: 'Innen / Außen',
    mfes_in_lbl: 'Innen-Mittelwert (1–10)', mfes_in_sub: 'Vertrauen zu Hause (0–10)',
    mfes_out_lbl: 'Außen-Mittelwert (11–14)', mfes_out_sub: 'Vertrauen unterwegs (0–10)',
    mmse_ssrs_hd: '⑤ MMSE Kognition & ⑥ SSRS Unterstützung', mmse_lbl: 'MMSE Gesamt (0–30)',
    mmse_illit: 'Cut-off ohne Schule: ≤17', mmse_prim: 'Cut-off Grundschule: ≤20', mmse_sec: 'Cut-off Sekundar+: ≤24',
    ssrs_lbl: 'SSRS Gesamt (12–66)', ssrs_sub: '≤22: geringe soziale Unterstützung',
    lsa_banner: '📍 Dokumentieren Sie jeden Lebensraum der <strong>letzten 4 Wochen</strong> samt Häufigkeit und Selbstständigkeit.',
    lsa_yes: '✅ Erreicht', lsa_no: 'Nicht erreicht', lsa_freq_q: 'Wie oft pro Woche?', lsa_ind_q: 'Selbstständigkeit?',
    yes: 'Ja', no: 'Nein',
    summary_hd: 'Auswertung', lsa_score_lbl: 'LSA-C Gesamtwert', model_prob_lbl: 'Modellierte Wahrscheinlichkeit',
    btn_save: '🔒 In SQLite speichern', btn_print: '🖨️ Druckansicht',
    scen_hd: '📊 Eingabeszenario-Rechner (Nicht-kausal)',
    scen_desc: 'Zeigt die rechnerische Änderung (Δ Modellrisiko) bei geänderten Eingaben; kein kausaler Therapieeffekt.',
    sl_tug: 'Szenario TUG (s)', sl_bi: 'Szenario Barthel-Index', sl_mfes: 'Szenario MFES', sl_gds: 'Szenario GDS-15', sl_ssrs: 'Szenario SSRS',
    calculating: 'Berechne...', scen_th1: 'Eingabeszenario', scen_th2: 'Modell-Wahrsch.', scen_th3: 'Δ Risiko',
    scen_banner_pre: 'Modellwahrscheinlichkeit im Szenario:', scen_noncausal: 'nicht-kausal',
    webber_hd: '🧭 Webber-Heuristikprofil (unvalidiert)',
    webber_note: 'Hinweis: Heuristischer Index und synthetisches Modell dienen nur der Software-Demonstration.',
    na_data: 'Daten unvollständig (N/A)',
    dom_physical: 'Physisch', dom_cognitive: 'Kognitiv', dom_psychological: 'Psychisch', dom_social: 'Sozial', dom_env: 'Umfeld / Finanzen',
    pat_list_hd: 'Pseudonymisierte Datensätze (AES-256-GCM)', refresh: 'Aktualisieren',
    login_to_view: 'Bitte anmelden, um Verlaufsdaten zu sehen.', no_patients: 'Noch keine Einträge gespeichert.',
    traj_hd: 'Längsschnittverlauf', new_visit: '+ Neuer Besuch', traj_visits: 'Besuche', traj_net: 'Netto', traj_cut: 'Grenze LSA=60',
    tbl_date: 'Datum', tbl_lsa: 'LSA', tbl_delta: 'ΔLSA', tbl_status: 'Status', tbl_risk: 'Wahrsch.', tbl_base: 'Baseline',
    al_red: 'Starker Abfall (Δ≤-10)', al_amber: 'Leichter Abfall (Δ≤-5)', al_green: 'Verbessert (Δ≥+5)', al_info: 'Baseline / Stabil',
    fb_hd: '💬 Nutzer-Feedback', fb_sub: 'Rückmeldungen eingeben (ohne personenbezogene Daten).',
    fb_c1: 'Bedienbarkeit / Workflow', fb_c2: 'Skalen & Berechnung', fb_c3: 'Szenario-Anzeige', fb_c4: 'Datenschutz & Rollen',
    fb_ph: 'Kommentar eingeben...', fb_submit: '📩 Absenden', fb_empty: 'Noch kein Feedback vorhanden.',
    sec_hd: '🛡️ Lokale Verschlüsselung & SHA-256-Kette', acct_btn: 'Konto / Login',
    cur_acct_lbl: 'Aktives Konto:', audit_hint: 'Lokale Audit-Hashkette prüfen (Forscher/Admin erforderlich).',
    btn_audit: '🔗 Hashkette prüfen', btn_export: '📤 CSV exportieren',
    cli_hd: '🔬 Forschungs-CLI', cli_sub: 'Nested-CV, Rekalibrierung und Audit-Prüfung über die Kommandozeile:',
    btn_prev: 'Zurück', btn_next: 'Weiter →', btn_review: 'Ergebnis →', btn_save_short: '🔒 Speichern',
    nav_assess: 'Erhebung', nav_traj: 'Verlauf', nav_sec: 'Sicherheit',
    modal_hd: '🔐 Lokale Anmeldung (RBAC)', close: 'Schließen',
    modal_sub: 'PBKDF2-HMAC-SHA256 · Automatische Sperre nach 15 Min.',
    demo_roles_lbl: 'Nur Demo-Modus — synthetische Rollen:',
    role_nurse_btn: '👩‍⚕️ Pflege<small>Erheben · Speichern</small>', role_res_btn: '🔬 Forschung<small>Export · Audit</small>', role_adm_btn: '🛡️ Admin<small>Vollzugriff</small>',
    role_nurse: '👩‍⚕️ Pflege', role_researcher: '🔬 Forschung', role_admin: '🛡️ Admin',
    user_ph: 'Benutzername', pass_ph: 'Passwort', btn_login: 'Anmelden', btn_logout: 'Abmelden',
    toast_login_fail: 'Anmeldung fehlgeschlagen', toast_signed_in: 'Angemeldet', toast_idle: 'Nach 15 Min. gesperrt',
    toast_signed_out: 'Abgemeldet und gesperrt', toast_need_login: 'Bitte zuerst anmelden',
    toast_pii_ok: '🛡️ Identifikator-Test blockiert (HTTP 400)', toast_pii_blocked: '🛡️ Direkter Identifikator blockiert',
    toast_fb_empty: 'Bitte Text eingeben', toast_fb_ok: '✅ Feedback gespeichert',
    toast_fb_pii: '🛡️ Blockiert: Identifikator-Muster erkannt', toast_export_ok: '✅ CSV exportiert',
    toast_export_deny: 'Export verweigert (Forscher/Admin nötig)', toast_loaded_pat: 'Stammdaten geladen; Skalen zurückgesetzt',
    audit_deny: '⛔ Zugriff verweigert: Forscher- oder Admin-Rolle nötig.',
    audit_ok: '✅ Lokale SHA-256-Kette intakt', audit_fail: '🚨 Kettenbruch erkannt',
    save_ok_base: '✅ Mit AES-256-GCM gespeichert', save_ok_fu: '✅ Gespeichert · ΔLSA',
    pii_banner_block: '🛡️ Eingeschränktes Feld/Muster blockiert',
    sc_tug: 'Einzeleingabe: TUG −3 s', sc_bi: 'Einzeleingabe: BI +10', sc_mfes: 'Einzeleingabe: MFES +2.0',
    sc_gds: 'Einzeleingabe: GDS-15 → 3', sc_ssrs: 'Einzeleingabe: SSRS +10', sc_comb: 'Kombiniert (TUG/BI/MFES/GDS/SSRS)',
    new_participant: '+ Neu', confirm_switch_id: 'Ein Wechsel der Studien-ID setzt die aktuellen Skalen für einen neuen Datensatz zurück. Fortfahren?',
    lock_title: 'Sitzung gesperrt', lock_sub: 'Geladene klinische Daten, Eingaben und Zugangsdaten wurden von diesem Bildschirm entfernt. Zum Fortfahren anmelden.',
    lock_unlock: '🔐 Anmelden zum Entsperren', loading_traj: 'Lade Verlauf...',
  },
  es: {
    page_title: 'LifeSpace-Stroke · Seguimiento clínico',
    app_title: 'LifeSpace Seguimiento', not_signed_in: 'Acceder',
    demo_banner: '⚠️ MODO DEMO SINTÉTICO — Solo demostración funcional; no ingrese datos reales de pacientes.',
    step0: '1. Registro', step1: '2. Escalas', step2: '3. Espacio vital', step3: '4. Resumen',
    pii_notice: '🛡️ <strong>Ingreso seudonimizado:</strong> Use solo código de estudio (sin nombre, teléfono, documento ni dirección).',
    test_pii: 'Probar filtro ID', intake_card: 'Registro de seguimiento', load_existing: 'Cargar existente →',
    study_id_lbl: 'Código de estudio (solo ASCII: letras, números, guiones)', study_id_ph: 'ej. IMMU-2026-004',
    visit_date_lbl: 'Fecha de visita', visit_label_lbl: 'Hito de seguimiento',
    vl_base: 'Basal', vl_1m: 'Seguimiento 1 mes', vl_3m: 'Seguimiento 3 meses', vl_6m: 'Seguimiento 6 meses', vl_comm: 'Visita comunitaria',
    sex_lbl: 'Sexo', sex_male: '👨 Hombre', sex_female: '👩 Mujer',
    edu_lbl: 'Escolaridad (ajusta punto de corte MMSE)',
    edu_illit: 'Sin estudios<small>MMSE ≤17</small>', edu_prim: 'Primaria<small>MMSE ≤20</small>', edu_sec: 'Secundaria+<small>MMSE ≤24</small>',
    env_lbl: 'Entorno domiciliario y caídas',
    chip_stairs: '🪜 Escaleras sin ascensor', chip_rural: '🌾 Rural / suburbano', chip_device: '🦯 Ayuda técnica', chip_fall: '⚠️ Caída (<1 año)',
    baseline_card: 'Variables clínicas basales',
    age_lbl: 'Edad', age_sub: 'Años (60–100)', nihss_lbl: 'NIHSS al ingreso', nihss_sub: 'Gravedad del ictus (0–42)',
    comorb_lbl: 'Comorbilidades', comorb_sub: 'HTA, diabetes, FA, etc.',
    income_lbl: 'Ingreso mensual familiar', income_sub: 'CNY (paso 500)',
    bmi_lbl: 'IMC (kg/m², opcional)', dur_lbl: 'Tiempo desde el ictus (meses, opc.)', opt_ph: 'Dejar vacío si falta',
    scale_lang_note: 'ℹ️ Interfaz en español; los ítems clínicos estandarizados (BI, GDS-15, LSA-C) se muestran en inglés para evitar traducciones no validadas.',
    tug_hd: '① Timed Up-and-Go (TUG)', tug_cut: '≥15 s indica alteración',
    tug_high: '⚠️ Movilidad reducida / riesgo de caída (≥15 s)', tug_ok: '✅ Movilidad funcional (<15 s)',
    watch_start: '⏱ Cronómetro', watch_stop: '⏹ Detener', watch_reset: '⏱ Repetir',
    tug_adj: 'Ajuste manual', tug_step: '±0,5 s por toque',
    bi_hd: '② Índice de Barthel (BI, 0–100)', bi_chk: 'Lista de ítems ▾', bi_tot: 'Total BI', bi_sub: 'Menor = mayor dependencia',
    gds_hd: '③ Escala de Depresión GDS-15 (0–15)', gds_chk: '15 ítems (inversión auto) ▾', gds_tot: 'Total GDS-15', gds_sub: '≥5 sugiere síntomas depresivos',
    mfes_hd: '④ MFES Eficacia ante caídas (<8,0)', mfes_split: 'Interior / exterior',
    mfes_in_lbl: 'Media interior (1–10)', mfes_in_sub: 'Confianza en casa (0–10)',
    mfes_out_lbl: 'Media exterior (11–14)', mfes_out_sub: 'Confianza en la calle (0–10)',
    mmse_ssrs_hd: '⑤ MMSE Cognición y ⑥ SSRS Apoyo social', mmse_lbl: 'Total MMSE (0–30)',
    mmse_illit: 'Corte sin estudios: ≤17', mmse_prim: 'Corte primaria: ≤20', mmse_sec: 'Corte secundaria+: ≤24',
    ssrs_lbl: 'Total SSRS (12–66)', ssrs_sub: '≤22 indica bajo apoyo social',
    lsa_banner: '📍 Registre cada zona alcanzada en las <strong>últimas 4 semanas</strong>, con frecuencia e independencia.',
    lsa_yes: '✅ Alcanzado', lsa_no: 'No alcanzado', lsa_freq_q: '¿Frecuencia semanal?', lsa_ind_q: '¿Nivel de independencia?',
    yes: 'Sí', no: 'No',
    summary_hd: 'Resumen de evaluación', lsa_score_lbl: 'Puntuación LSA-C', model_prob_lbl: 'Prob. modelada',
    btn_save: '🔒 Guardar en SQLite', btn_print: '🖨️ Hoja imprimible',
    scen_hd: '📊 Calculadora de escenarios (No causal)',
    scen_desc: 'Muestra el cambio matemático (Δ riesgo modelado) al variar entradas; no estima efectos causales.',
    sl_tug: 'Escenario TUG (s)', sl_bi: 'Escenario Barthel', sl_mfes: 'Escenario MFES', sl_gds: 'Escenario GDS-15', sl_ssrs: 'Escenario SSRS',
    calculating: 'Calculando...', scen_th1: 'Escenario de entrada', scen_th2: 'Prob. modelada', scen_th3: 'Δ Riesgo',
    scen_banner_pre: 'Probabilidad bajo entradas personalizadas:', scen_noncausal: 'no causal',
    webber_hd: '🧭 Perfil heurístico tipo Webber (no validado)',
    webber_note: 'Nota: el índice heurístico y el modelo sintético sirven solo como demostración funcional del software.',
    na_data: 'Datos insuficientes (N/A)',
    dom_physical: 'Físico', dom_cognitive: 'Cognitivo', dom_psychological: 'Psicológico', dom_social: 'Social', dom_env: 'Entorno / Econ.',
    pat_list_hd: 'Participantes seudonimizados (AES-256-GCM)', refresh: 'Actualizar',
    login_to_view: 'Inicie sesión para ver registros longitudinales.', no_patients: 'Aún no hay participantes guardados.',
    traj_hd: 'Trayectoria longitudinal', new_visit: '+ Nueva visita', traj_visits: 'visitas', traj_net: 'neto', traj_cut: 'Límite LSA=60',
    tbl_date: 'Fecha', tbl_lsa: 'LSA', tbl_delta: 'ΔLSA', tbl_status: 'Estado', tbl_risk: 'Prob.', tbl_base: 'Basal',
    al_red: 'Descenso marcado (Δ≤-10)', al_amber: 'Descenso leve (Δ≤-5)', al_green: 'Mejoría (Δ≥+5)', al_info: 'Basal / Estable',
    fb_hd: '💬 Comentarios de usabilidad', fb_sub: 'Comparta sugerencias (sin incluir datos personales).',
    fb_c1: 'Flujo de trabajo / usabilidad', fb_c2: 'Escalas y puntuación', fb_c3: 'Escenarios del modelo', fb_c4: 'Privacidad y acceso',
    fb_ph: 'Escriba sus sugerencias...', fb_submit: '📩 Enviar', fb_empty: 'Sin comentarios aún.',
    sec_hd: '🛡️ Cifrado local y cadena SHA-256', acct_btn: 'Cuenta / Acceso',
    cur_acct_lbl: 'Cuenta actual:', audit_hint: 'Verificar cadena local de auditoría (requiere investigador o admin).',
    btn_audit: '🔗 Verificar cadena', btn_export: '📤 Exportar CSV',
    cli_hd: '🔬 Comandos CLI de investigación', cli_sub: 'Ejecute validación cruzada anidada, recalibración y auditoría por CLI:',
    btn_prev: 'Atrás', btn_next: 'Siguiente →', btn_review: 'Resumen →', btn_save_short: '🔒 Guardar',
    nav_assess: 'Evaluar', nav_traj: 'Trayectoria', nav_sec: 'Seguridad',
    modal_hd: '🔐 Autenticación local (RBAC)', close: 'Cerrar',
    modal_sub: 'PBKDF2-HMAC-SHA256 · Bloqueo tras 15 min de inactividad.',
    demo_roles_lbl: 'Solo modo demo — cuentas sintéticas:',
    role_nurse_btn: '👩‍⚕️ Enfermería<small>Evaluar · Guardar</small>', role_res_btn: '🔬 Investigador<small>Exportar · Audit</small>', role_adm_btn: '🛡️ Admin<small>Acceso total</small>',
    role_nurse: '👩‍⚕️ Enfermería', role_researcher: '🔬 Investigador', role_admin: '🛡️ Admin',
    user_ph: 'Usuario', pass_ph: 'Contraseña', btn_login: 'Iniciar sesión', btn_logout: 'Cerrar sesión',
    toast_login_fail: 'Error de acceso', toast_signed_in: 'Sesión iniciada', toast_idle: 'Sesión cerrada por inactividad',
    toast_signed_out: 'Sesión bloqueada', toast_need_login: 'Inicie sesión antes de guardar',
    toast_pii_ok: '🛡️ Prueba de filtro bloqueada (HTTP 400)', toast_pii_blocked: '🛡️ Identificador directo bloqueado',
    toast_fb_empty: 'Ingrese un comentario', toast_fb_ok: '✅ Comentario guardado',
    toast_fb_pii: '🛡️ Bloqueado: patrón identificador detectado', toast_export_ok: '✅ CSV exportado',
    toast_export_deny: 'Exportación denegada', toast_loaded_pat: 'Datos cargados; escalas reiniciadas',
    audit_deny: '⛔ Acceso denegado: requiere rol investigador o admin.',
    audit_ok: '✅ Cadena SHA-256 local verificada', audit_fail: '🚨 Ruptura de cadena detectada',
    save_ok_base: '✅ Guardado con AES-256-GCM', save_ok_fu: '✅ Guardado · ΔLSA',
    pii_banner_block: '🛡️ Campo o patrón restringido bloqueado',
    sc_tug: 'Entrada única: TUG −3 s', sc_bi: 'Entrada única: BI +10', sc_mfes: 'Entrada única: MFES +2.0',
    sc_gds: 'Entrada única: GDS-15 → 3', sc_ssrs: 'Entrada única: SSRS +10', sc_comb: 'Combinado (TUG/BI/MFES/GDS/SSRS)',
    new_participant: '+ Nuevo', confirm_switch_id: 'Cambiar el código de estudio reiniciará las escalas actuales para un nuevo participante. ¿Continuar?',
    lock_title: 'Sesión bloqueada', lock_sub: 'Los registros clínicos cargados, el formulario y las credenciales se han borrado de la pantalla. Inicie sesión para continuar.',
    lock_unlock: '🔐 Iniciar sesión', loading_traj: 'Cargando trayectoria...',
  },
  ja: {
    page_title: 'LifeSpace-Stroke · 臨床フォローアップ',
    app_title: 'LifeSpace フォローアップ', not_signed_in: 'ログイン',
    demo_banner: '⚠️ 合成デモモード — 機能確認専用です。実患者データの入力や院内・外部ネットワーク公開は禁止です。',
    step0: '1. 基本情報', step1: '2. 臨床尺度', step2: '3. 生活空間', step3: '4. 要約',
    pii_notice: '🛡️ <strong>仮名化入力：</strong>研究IDのみ入力してください（氏名・電話・マイナンバー・住所・診察券番号は不可）。',
    test_pii: 'ID検知テスト', intake_card: '参加者フォローアップ登録', load_existing: '既存を開く →',
    study_id_lbl: '研究ID（半角英数字・ハイフンのみ）', study_id_ph: '例: IMMU-2026-004',
    visit_date_lbl: '評価日', visit_label_lbl: 'フォロー時点',
    vl_base: 'ベースライン', vl_1m: '退院1か月', vl_3m: '退院3か月', vl_6m: '退院6か月', vl_comm: '訪問評価',
    sex_lbl: '性別', sex_male: '👨 男性', sex_female: '👩 女性',
    edu_lbl: '教育歴（MMSEカットオフ連動）',
    edu_illit: '就学なし<small>MMSE ≤17</small>', edu_prim: '初等<small>MMSE ≤20</small>', edu_sec: '中等以上<small>MMSE ≤24</small>',
    env_lbl: '住環境・転倒歴（複数選択可）',
    chip_stairs: '🪜 エレベーターなし階段', chip_rural: '🌾 郊外・農村', chip_device: '🦯 歩行補助具使用', chip_fall: '⚠️ 過去1年転倒歴',
    baseline_card: 'ベースライン指標',
    age_lbl: '年齢', age_sub: '歳（60–100）', nihss_lbl: '入院時NIHSS', nihss_sub: '脳卒中重症度（0–42）',
    comorb_lbl: '併存疾患数', comorb_sub: '高血圧・糖尿病・心房細動など',
    income_lbl: '世帯月収', income_sub: 'CNY（500刻み）',
    bmi_lbl: 'BMI (kg/m², 任意)', dur_lbl: '発症後期間（月, 任意）', opt_ph: '未測定は空欄',
    scale_lang_note: 'ℹ️ UIは日本語表示です。標準化尺度項目（BI・GDS-15・LSA-C）は未検証翻訳を避けるため英語標準表記を維持しています。',
    tug_hd: '① Timed Up-and-Go (TUG)', tug_cut: '≥15秒で移動機能低下',
    tug_high: '⚠️ 移動機能低下・転倒リスク（≥15秒）', tug_ok: '✅ 歩行移動良好（<15秒）',
    watch_start: '⏱ 計測開始', watch_stop: '⏹ 停止', watch_reset: '⏱ 再計測',
    tug_adj: '手動微調整', tug_step: '±0.5秒',
    bi_hd: '② Barthel Index (BI, 0–100)', bi_chk: '項目チェック ▾', bi_tot: 'BI 合計', bi_sub: '低いほど介助度が高い',
    gds_hd: '③ 高齢者うつ尺度 GDS-15 (0–15)', gds_chk: '15項目自動逆転 ▾', gds_tot: 'GDS-15 合計', gds_sub: '≥5で抑うつ傾向',
    mfes_hd: '④ MFES 転倒自己効力感 (<8.0)', mfes_split: '屋内・屋外別',
    mfes_in_lbl: '屋内平均 (1–10)', mfes_in_sub: '自宅内自信度 (0–10)',
    mfes_out_lbl: '屋外平均 (11–14)', mfes_out_sub: '外出・横断自信度 (0–10)',
    mmse_ssrs_hd: '⑤ MMSE 認知 & ⑥ SSRS 社会的支援', mmse_lbl: 'MMSE 合計 (0–30)',
    mmse_illit: '就学なしカットオフ：≤17', mmse_prim: '初等教育カットオフ：≤20', mmse_sec: '中等以上カットオフ：≤24',
    ssrs_lbl: 'SSRS 合計 (12–66)', ssrs_sub: '≤22で低支援',
    lsa_banner: '📍 <strong>過去4週間</strong>に到達した生活空間レベル、週あたり頻度、自立度を選択してください。',
    lsa_yes: '✅ 到達あり', lsa_no: 'なし', lsa_freq_q: '週あたりの頻度', lsa_ind_q: '自立度',
    yes: 'はい', no: 'いいえ',
    summary_hd: '評価サマリー', lsa_score_lbl: 'LSA-C 合計点', model_prob_lbl: 'モデル予測確率',
    btn_save: '🔒 SQLiteへ保存', btn_print: '🖨️ 印刷用シート',
    scen_hd: '📊 モデル入力シナリオ試算（非因果）',
    scen_desc: '入力値変更に伴うモデル予測確率の数学的変化（Δ）を示します。因果的介入効果ではありません。',
    sl_tug: 'シナリオ TUG (秒)', sl_bi: 'シナリオ BI', sl_mfes: 'シナリオ MFES', sl_gds: 'シナリオ GDS-15', sl_ssrs: 'シナリオ SSRS',
    calculating: '計算中...', scen_th1: '入力シナリオ', scen_th2: '予測確率', scen_th3: 'Δ モデル確率',
    scen_banner_pre: 'カスタム入力時の予測確率：', scen_noncausal: '非因果',
    webber_hd: '🧭 Webber風ヒューリスティック指標（未検証）',
    webber_note: '注：ヒューリスティック指数と内蔵合成モデルはソフトウェア機能デモ専用であり、臨床判断に代わるものではありません。',
    na_data: 'データ不足 (N/A)',
    dom_physical: '身体機能', dom_cognitive: '認知機能', dom_psychological: '心理状態', dom_social: '社会支援', dom_env: '環境・経済',
    pat_list_hd: '登録済み仮名化対象者（AES-256-GCM）', refresh: '更新',
    login_to_view: 'ログインすると縦断記録を閲覧できます。', no_patients: '登録データがありません。',
    traj_hd: '縦断推移', new_visit: '+ 新規評価', traj_visits: '回', traj_net: '純変化', traj_cut: '制限基準 LSA=60',
    tbl_date: '日付', tbl_lsa: 'LSA', tbl_delta: 'ΔLSA', tbl_status: '状態', tbl_risk: '確率', tbl_base: '初回',
    al_red: '大幅低下 (Δ≤-10)', al_amber: '軽度低下 (Δ≤-5)', al_green: '改善 (Δ≥+5)', al_info: '基準 / 安定',
    fb_hd: '💬 ユーザビリティ提案', fb_sub: '改善提案を送信できます（個人情報は記入しないでください）。',
    fb_c1: '操作性・ワークフロー', fb_c2: '尺度チェックと自動採点', fb_c3: '入力シナリオ表示', fb_c4: 'プライバシー・権限',
    fb_ph: 'ご意見・改善案を入力...', fb_submit: '📩 送信', fb_empty: 'フィードバックはまだありません。',
    sec_hd: '🛡️ ローカル暗号化 & SHA-256 監査チェーン', acct_btn: 'アカウント',
    cur_acct_lbl: '現在のアカウント：', audit_hint: 'ローカル監査ハッシュ連鎖の整合性を確認します（研究者・管理者権限）。',
    btn_audit: '🔗 ハッシュ検証', btn_export: '📤 CSV出力',
    cli_hd: '🔬 研究用 CLI コマンド', cli_sub: 'ネストCV比較、再較正、監査検証はCLIから実行できます：',
    btn_prev: '戻る', btn_next: '次へ →', btn_review: '要約へ →', btn_save_short: '🔒 保存',
    nav_assess: '評価', nav_traj: '推移', nav_sec: 'セキュリティ',
    modal_hd: '🔐 ローカル認証 (RBAC)', close: '閉じる',
    modal_sub: 'PBKDF2-HMAC-SHA256 · 15分無操作で自動ロック。',
    demo_roles_lbl: 'デモモード専用 — 合成アカウント切替：',
    role_nurse_btn: '👩‍⚕️ 看護師<small>評価・保存</small>', role_res_btn: '🔬 研究者<small>出力・監査</small>', role_adm_btn: '🛡️ 管理者<small>全権限</small>',
    role_nurse: '👩‍⚕️ 看護師', role_researcher: '🔬 研究者', role_admin: '🛡️ 管理者',
    user_ph: 'ユーザー名', pass_ph: 'パスワード', btn_login: 'ログイン', btn_logout: 'ログアウト',
    toast_login_fail: 'ログイン失敗', toast_signed_in: 'ログイン完了', toast_idle: '15分経過のため自動ロック',
    toast_signed_out: 'ログアウトしました', toast_need_login: '保存前にログインしてください',
    toast_pii_ok: '🛡️ 識別子ブロック確認 (HTTP 400)', toast_pii_blocked: '🛡️ 直接識別子をブロックしました',
    toast_fb_empty: '内容を入力してください', toast_fb_ok: '✅ 保存しました',
    toast_fb_pii: '🛡️ 識別子パターンを検出しブロックしました', toast_export_ok: '✅ CSVを出力しました',
    toast_export_deny: '出力権限がありません', toast_loaded_pat: '基本情報を読込・尺度をリセットしました',
    audit_deny: '⛔ 権限不足：研究者または管理者ロールが必要です。',
    audit_ok: '✅ ローカルSHA-256チェーン正常', audit_fail: '🚨 監査チェーン不整合を検出',
    save_ok_base: '✅ AES-256-GCMで保存しました', save_ok_fu: '✅ 保存完了 · 前回比 ΔLSA',
    pii_banner_block: '🛡️ 制限項目・識別子パターンを検出',
    sc_tug: '単一入力: TUG −3秒', sc_bi: '単一入力: BI +10', sc_mfes: '単一入力: MFES +2.0',
    sc_gds: '単一入力: GDS-15 → 3', sc_ssrs: '単一入力: SSRS +10', sc_comb: '複合入力 (TUG/BI/MFES/GDS/SSRS)',
    new_participant: '+ 新規', confirm_switch_id: '研究IDを変更すると現在の尺度入力をリセットし、新規対象者として開始します。続けますか？',
    lock_title: 'セッションをロックしました', lock_sub: '画面上の臨床データ・フォーム入力・認証情報を消去しました。再開するにはログインしてください。',
    lock_unlock: '🔐 ログインして解除', loading_traj: '推移を読込中...',
  },
  ko: {
    page_title: 'LifeSpace-Stroke · 임상 추적 평가',
    app_title: 'LifeSpace 추적평가', not_signed_in: '로그인',
    demo_banner: '⚠️ 합성 데모 모드 — 소프트웨어 기능 시연 전용입니다. 실제 환자 정보를 입력하지 마세요.',
    step0: '1. 기본정보', step1: '2. 임상척도', step2: '3. 생활공간', step3: '4. 요약',
    pii_notice: '🛡️ <strong>가명화 입력:</strong> 연구 ID만 입력하세요(이름, 전화번호, 주민번호, 주소, 병록번호 금지).',
    test_pii: 'ID 차단 테스트', intake_card: '참여자 추적 등록', load_existing: '기존 불러오기 →',
    study_id_lbl: '연구 ID (ASCII 영문/숫자/하이픈만 허용)', study_id_ph: '예: IMMU-2026-004',
    visit_date_lbl: '방문 일자', visit_label_lbl: '추적 시점',
    vl_base: '기초평가', vl_1m: '퇴원 1개월', vl_3m: '퇴원 3개월', vl_6m: '퇴원 6개월', vl_comm: '지역사회 방문',
    sex_lbl: '성별', sex_male: '👨 남성', sex_female: '👩 여성',
    edu_lbl: '교육 수준 (MMSE 기준 자동 연동)',
    edu_illit: '무학<small>MMSE ≤17</small>', edu_prim: '초등<small>MMSE ≤20</small>', edu_sec: '중등 이상<small>MMSE ≤24</small>',
    env_lbl: '주거 환경 및 낙상 이력',
    chip_stairs: '🪜 승강기 없는 계단', chip_rural: '🌾 농촌/교외', chip_device: '🦯 보행보조기 사용', chip_fall: '⚠️ 최근 1년 낙상',
    baseline_card: '임상 기초 지표',
    age_lbl: '연령', age_sub: '세 (60–100)', nihss_lbl: '입원 NIHSS', nihss_sub: '뇌졸중 중증도 (0–42)',
    comorb_lbl: '동반질환 수', comorb_sub: '고혈압, 당뇨, 심방세동 등',
    income_lbl: '월 가구소득', income_sub: 'CNY (500 단위)',
    bmi_lbl: 'BMI (kg/m², 선택)', dur_lbl: '발병 후 기간(개월, 선택)', opt_ph: '미측정 시 공란',
    scale_lang_note: 'ℹ️ 한국어 인터페이스입니다. 표준화 척도 문항(BI, GDS-15, LSA-C)은 미검증 번역을 피하기 위해 영문 표준 표기를 유지합니다.',
    tug_hd: '① Timed Up-and-Go (TUG)', tug_cut: '≥15초: 이동 기능 저하',
    tug_high: '⚠️ 이동 기능 저하 / 낙상 위험 (≥15초)', tug_ok: '✅ 정상 이동 기능 (<15초)',
    watch_start: '⏱ 초시계 시작', watch_stop: '⏹ 정지', watch_reset: '⏱ 재측정',
    tug_adj: '수동 미세조정', tug_step: '±0.5초',
    bi_hd: '② 바델 지수 (BI, 0–100)', bi_chk: '항목 체크 ▾', bi_tot: 'BI 총점', bi_sub: '낮을수록 의존도 높음',
    gds_hd: '③ 노인우울척도 GDS-15 (0–15)', gds_chk: '15문항 자동역채점 ▾', gds_tot: 'GDS-15 총점', gds_sub: '≥5점 우울 증상 시사',
    mfes_hd: '④ MFES 낙상효능감 (<8.0)', mfes_split: '실내/실외 구분',
    mfes_in_lbl: '실내 평균 (1–10)', mfes_in_sub: '가정 내 자신감 (0–10)',
    mfes_out_lbl: '실외 평균 (11–14)', mfes_out_sub: '외출 자신감 (0–10)',
    mmse_ssrs_hd: '⑤ MMSE 인지 & ⑥ SSRS 사회적 지지', mmse_lbl: 'MMSE 총점 (0–30)',
    mmse_illit: '무학 기준: ≤17', mmse_prim: '초등 기준: ≤20', mmse_sec: '중등 이상 기준: ≤24',
    ssrs_lbl: 'SSRS 총점 (12–66)', ssrs_sub: '≤22 낮은 사회적 지지',
    lsa_banner: '📍 <strong>최근 4주간</strong> 도달한 생활공간 영역과 주간 빈도, 독립성을 기록하세요.',
    lsa_yes: '✅ 도달', lsa_no: '미도달', lsa_freq_q: '주당 빈도', lsa_ind_q: '독립성 수준',
    yes: '예', no: '아니오',
    summary_hd: '평가 요약', lsa_score_lbl: 'LSA-C 총점', model_prob_lbl: '모델 예측 확률',
    btn_save: '🔒 SQLite 저장', btn_print: '🖨️ 인쇄용 보고서',
    scen_hd: '📊 모델 입력 시나리오 계산기 (비인과)',
    scen_desc: '입력값 변경 시 모델 예측 확률의 수학적 변화(Δ)를 보여주며 인과적 치료 효과를 의미하지 않습니다.',
    sl_tug: '시나리오 TUG (초)', sl_bi: '시나리오 BI', sl_mfes: '시나리오 MFES', sl_gds: '시나리오 GDS-15', sl_ssrs: '시나리오 SSRS',
    calculating: '계산 중...', scen_th1: '입력 시나리오', scen_th2: '예측 확률', scen_th3: 'Δ 모델 위험',
    scen_banner_pre: '사용자 입력 시나리오 예측 확률:', scen_noncausal: '비인과',
    webber_hd: '🧭 Webber 기반 휴리스틱 프로필 (미검증)',
    webber_note: '참고: 휴리스틱 지수와 내장 합성 모델은 소프트웨어 기능 시연용이며 임상 판단을 대체하지 않습니다.',
    na_data: '자료 부족 (N/A)',
    dom_physical: '신체기능', dom_cognitive: '인지기능', dom_psychological: '심리정서', dom_social: '사회지지', dom_env: '환경/경제',
    pat_list_hd: '가명화 참여자 목록 (AES-256-GCM)', refresh: '새로고침',
    login_to_view: '로그인 후 추적 기록을 확인할 수 있습니다.', no_patients: '저장된 참여자가 없습니다.',
    traj_hd: '종단 추이', new_visit: '+ 새 방문', traj_visits: '회', traj_net: '순변화', traj_cut: '제한선 LSA=60',
    tbl_date: '일자', tbl_lsa: 'LSA', tbl_delta: 'ΔLSA', tbl_status: '상태', tbl_risk: '확률', tbl_base: '기초',
    al_red: '큰 감소 (Δ≤-10)', al_amber: '경미 감소 (Δ≤-5)', al_green: '호전 (Δ≥+5)', al_info: '기초 / 안정',
    fb_hd: '💬 사용성 피드백', fb_sub: '개선 의견을 남겨주세요(개인 식별 정보 입력 금지).',
    fb_c1: '업무 흐름 / 사용성', fb_c2: '척도 체크 및 자동채점', fb_c3: '입력 시나리오 표시', fb_c4: '개인정보 / 권한',
    fb_ph: '의견을 입력하세요...', fb_submit: '📩 제출', fb_empty: '등록된 피드백이 없습니다.',
    sec_hd: '🛡️ 로컬 암호화 & SHA-256 해시 체인', acct_btn: '계정 / 로그인',
    cur_acct_lbl: '현재 계정:', audit_hint: '로컬 감사 해시 체인 연속성을 검증합니다(연구자/관리자 권한).',
    btn_audit: '🔗 해시 체인 검증', btn_export: '📤 CSV 내보내기',
    cli_hd: '🔬 연구용 CLI 명령', cli_sub: '중첩 교차검증, 로지스틱 재보정 및 감사 검증을 CLI에서 실행합니다:',
    btn_prev: '이전', btn_next: '다음 →', btn_review: '요약 →', btn_save_short: '🔒 저장',
    nav_assess: '평가', nav_traj: '추이', nav_sec: '보안',
    modal_hd: '🔐 로컬 인증 (RBAC)', close: '닫기',
    modal_sub: 'PBKDF2-HMAC-SHA256 · 15분 유휴 시 자동 잠금.',
    demo_roles_lbl: '데모 모드 전용 — 합성 계정 전환:',
    role_nurse_btn: '👩‍⚕️ 간호사<small>평가·저장</small>', role_res_btn: '🔬 연구자<small>내보내기·감사</small>', role_adm_btn: '🛡️ 관리자<small>전체 권한</small>',
    role_nurse: '👩‍⚕️ 간호사', role_researcher: '🔬 연구자', role_admin: '🛡️ 관리자',
    user_ph: '사용자명', pass_ph: '비밀번호', btn_login: '로그인', btn_logout: '잠금 및 로그아웃',
    toast_login_fail: '로그인 실패', toast_signed_in: '로그인됨', toast_idle: '15분 유휴로 자동 잠금됨',
    toast_signed_out: '로그아웃되었습니다', toast_need_login: '저장 전 먼저 로그인하세요',
    toast_pii_ok: '🛡️ 식별자 차단 테스트 성공 (HTTP 400)', toast_pii_blocked: '🛡️ 직접 식별자 입력 차단됨',
    toast_fb_empty: '내용을 입력하세요', toast_fb_ok: '✅ 피드백 저장됨',
    toast_fb_pii: '🛡️ 차단됨: 식별자 패턴 감지', toast_export_ok: '✅ CSV 내보내기 완료',
    toast_export_deny: '내보내기 거부됨(연구자/관리자 필요)', toast_loaded_pat: '기본정보 로드 완료; 척도 초기화됨',
    audit_deny: '⛔ 권한 부족: 연구자 또는 관리자 역할이 필요합니다.',
    audit_ok: '✅ 로컬 SHA-256 해시 체인 정상', audit_fail: '🚨 감사 체인 손상 감지',
    save_ok_base: '✅ AES-256-GCM 암호화 저장 완료', save_ok_fu: '✅ 저장 완료 · 이전 대비 ΔLSA',
    pii_banner_block: '🛡️ 제한 필드/식별자 패턴 차단됨',
    sc_tug: '단일 입력: TUG −3초', sc_bi: '단일 입력: BI +10', sc_mfes: '단일 입력: MFES +2.0',
    sc_gds: '단일 입력: GDS-15 → 3', sc_ssrs: '단일 입력: SSRS +10', sc_comb: '복합 입력 (TUG/BI/MFES/GDS/SSRS)',
    new_participant: '+ 신규', confirm_switch_id: '연구 ID를 변경하면 현재 척도 입력을 초기화하고 새 참여자로 시작합니다. 계속하시겠습니까?',
    lock_title: '세션이 잠겼습니다', lock_sub: '화면에 표시된 임상 기록, 입력값 및 인증 정보가 모두 지워졌습니다. 계속하려면 로그인하세요.',
    lock_unlock: '🔐 로그인하여 잠금 해제', loading_traj: '추이 불러오는 중...',
  }
};

function t(key) {
  const dict = I18N[LANG] || I18N.en;
  return (dict[key] != null) ? dict[key] : (I18N.en[key] != null ? I18N.en[key] : key);
}
function apiLang() { return LANG === 'zh' ? 'zh' : 'en'; }
function detectLang() {
  try {
    const q = new URLSearchParams((window.location && window.location.search) || '').get('lang');
    if (q && I18N[q.toLowerCase()]) return q.toLowerCase();
  } catch (_) {}
  try {
    const saved = window.localStorage && window.localStorage.getItem('ls_lang');
    if (saved && I18N[saved]) return saved;
  } catch (_) {}
  const nav = ((typeof navigator !== 'undefined' && navigator.language) || 'en').toLowerCase().slice(0, 2);
  return I18N[nav] ? nav : 'en';
}

const BI_ITEMS = [
  {k:'feeding', en:'Feeding', zh:'进食', o:[0,5,10], v:10},
  {k:'bathing', en:'Bathing', zh:'洗澡', o:[0,5], v:5},
  {k:'grooming', en:'Grooming', zh:'修饰洗漱', o:[0,5], v:5},
  {k:'dressing', en:'Dressing', zh:'穿衣', o:[0,5,10], v:5},
  {k:'bowels', en:'Bowels', zh:'大便控制', o:[0,5,10], v:10},
  {k:'bladder', en:'Bladder', zh:'小便控制', o:[0,5,10], v:10},
  {k:'toilet', en:'Toilet use', zh:'如厕', o:[0,5,10], v:5},
  {k:'transfers', en:'Transfers', zh:'床椅转移', o:[0,5,10,15], v:10},
  {k:'mobility', en:'Mobility (level)', zh:'平地行走', o:[0,5,10,15], v:10},
  {k:'stairs', en:'Stairs', zh:'上下楼梯', o:[0,5,10], v:5}
];
let BI_MAP = Object.fromEntries(BI_ITEMS.map(x => [x.k, x.v]));

const GDS_Q_EN = [
  '1. Basically satisfied with life? (Reverse)','2. Dropped many activities/interests?','3. Feel life is empty?',
  '4. Often get bored?','5. In good spirits most of the time? (Reverse)','6. Afraid something bad will happen?',
  '7. Feel happy most of the time? (Reverse)','8. Often feel helpless?','9. Prefer to stay at home?',
  '10. More memory problems than most?','11. Wonderful to be alive now? (Reverse)','12. Feel pretty worthless?',
  '13. Feel full of energy? (Reverse)','14. Feel situation is hopeless?','15. Think most people are better off?'
];
const GDS_Q_ZH = [
  '1. 对目前生活基本满意？（反向）','2. 放弃了许多原有兴趣？','3. 觉得生活空虚？',
  '4. 经常感到无聊？','5. 大部分时间情绪好？（反向）','6. 害怕会有坏事发生？',
  '7. 大部分时间开心？（反向）','8. 经常感到无助？','9. 宁愿待在家不愿出门？',
  '10. 觉得记忆力比别人差？','11. 觉得活着很美好？（反向）','12. 觉得自己很没用？',
  '13. 觉得精力充沛？（反向）','14. 觉得处境毫无希望？','15. 觉得别人都比自己好？'
];
const GDS_REV = new Set([1,5,7,11,13]);
const GDS_DEFAULT = [1,1,1,0,1,1,0,1,1,0,1,0,0,0,0];
const GDS_CLEAN = [1,0,0,0,1,0,1,0,0,0,1,0,1,0,0];
let GDS_ANS = [...GDS_DEFAULT];

function computeBiTotal(map) {
  return Object.values(map).reduce((a, b) => a + b, 0);
}
function computeGdsTotal(ans) {
  let tot = 0;
  ans.forEach((a, idx) => { tot += GDS_REV.has(idx + 1) ? (a === 0 ? 1 : 0) : (a === 1 ? 1 : 0); });
  return tot;
}
function makeCleanBiMap() {
  return Object.fromEntries(BI_ITEMS.map(x => [x.k, x.o[x.o.length - 1]]));
}

const LSA_META = [
  {k:1, en:'L1 · Other rooms inside home', ens:'Living room, kitchen, balcony', zh:'L1 · 卧室外、家门内', zhs:'客厅、厨房、阳台', r:true, f:4, i:1.5},
  {k:2, en:'L2 · Area outside home', ens:'Porch, hallway, yard', zh:'L2 · 家门外、楼栋/院内', zhs:'楼道、门口、小院', r:true, f:3, i:1.5},
  {k:3, en:'L3 · Neighborhood', ens:'Local streets, nearby park', zh:'L3 · 小区/邻里范围内', zhs:'小区散步、邻里广场', r:true, f:2, i:1.5},
  {k:4, en:'L4 · Within town / district', ens:'Market, community clinic', zh:'L4 · 本街道/乡镇内', zhs:'菜市场、社区医院', r:false, f:1, i:1.5},
  {k:5, en:'L5 · Beyond town', ens:'Cross-city travel or visits', zh:'L5 · 本街道/城区以外', zhs:'跨区出行、探亲旅游', r:false, f:1, i:1.5}
];
let LSA = LSA_META.map(x => ({level:x.k, reached:x.r, frequency:x.f, independence:x.i}));

function esc(s) {
  return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}
function toast(msg, kind='info') {
  const el = document.getElementById('toast');
  el.textContent = msg; el.className = kind; el.style.display = 'block';
  clearTimeout(el._t); el._t = setTimeout(() => { el.style.display = 'none'; }, 3600);
}
async function api(path, {method='GET', body=null, auth=true, token=null} = {}) {
  const headers = {};
  if (body !== null) headers['Content-Type'] = 'application/json';
  const bearer = token !== null ? token : (auth ? TOKEN : null);
  if (bearer) headers['Authorization'] = `Bearer ${bearer}`;
  if (TOKEN && token === null) IDLE_SEC = 900;
  const resp = await fetch(path, { method, headers, body: body !== null ? JSON.stringify(body) : undefined });
  const ct = resp.headers.get('content-type') || '';
  return { ok: resp.ok, status: resp.status, data: ct.includes('application/json') ? await resp.json() : await resp.text() };
}

function roleLabel(role) {
  return { nurse: t('role_nurse'), researcher: t('role_researcher'), admin: t('role_admin') }[role] || role;
}
function updateMmseHint() {
  const edu = segVal('sg-edu') || 'primary';
  const key = { illiterate: 'mmse_illit', primary: 'mmse_prim', secondary_plus: 'mmse_sec' }[edu] || 'mmse_prim';
  document.getElementById('mmse-hint').textContent = t(key);
}
function applyI18n() {
  if (document.documentElement) document.documentElement.lang = LANG;
  document.title = t('page_title');
  const sel = document.getElementById('lang-select');
  if (sel) sel.value = LANG;
  document.querySelectorAll('[data-i18n]').forEach(el => {
    const k = el.getAttribute('data-i18n');
    if (k === 'not_signed_in' && USER) return;
    el.textContent = t(k);
  });
  document.querySelectorAll('[data-i18n-html]').forEach(el => {
    el.innerHTML = t(el.getAttribute('data-i18n-html'));
  });
  document.querySelectorAll('[data-i18n-ph]').forEach(el => {
    el.placeholder = t(el.getAttribute('data-i18n-ph'));
  });
  const noteEl = document.getElementById('scale-lang-note');
  if (noteEl) {
    const note = t('scale_lang_note');
    noteEl.textContent = note;
    noteEl.style.display = note ? 'block' : 'none';
  }
  if (USER) {
    const r = roleLabel(USER.role);
    document.getElementById('hdr-user').textContent = r;
    document.getElementById('sec-role-txt').textContent = `${r} (${USER.username})`;
  }
  updateMmseHint();
  updateTugUI(parseFloat(document.getElementById('tug').value) || 17.5);
  document.getElementById('btn-next').textContent = CUR_STEP === 3 ? t('btn_save_short') : (CUR_STEP === 2 ? t('btn_review') : t('btn_next'));
  renderChecklists();
  renderLsa();
}
function setLang(code) {
  LANG = I18N[code] ? code : 'en';
  try { if (window.localStorage) window.localStorage.setItem('ls_lang', LANG); } catch (_) {}
  applyI18n();
  evaluateLive();
  if (CUR_VIEW === 1 && TOKEN) loadPatients();
  if (CUR_VIEW === 2 && TOKEN) loadFeedback();
}

function alertMeta(level) {
  if (level === 'red') return { cls: 'tag-red', banner: 'red', label: t('al_red'), color: '#c62828' };
  if (level === 'amber') return { cls: 'tag-amber', banner: 'amber', label: t('al_amber'), color: '#b45309' };
  if (level === 'green') return { cls: 'tag-green', banner: 'green', label: t('al_green'), color: '#15803d' };
  return { cls: 'tag-gray', banner: 'info', label: t('al_info'), color: '#0d5c75' };
}

function switchView(v) {
  CUR_VIEW = v;
  [0,1,2].forEach(i => {
    document.getElementById(`view${i}`).classList.toggle('active', i === v);
    document.getElementById(`bn-${i}`).classList.toggle('active', i === v);
  });
  document.getElementById('wiz-progress').style.display = v === 0 ? 'block' : 'none';
  document.getElementById('wiz-footer').style.display = v === 0 ? 'flex' : 'none';
  document.getElementById('scroll-area').scrollTop = 0;
  if (v === 1 && TOKEN) loadPatients();
  if (v === 2 && TOKEN) loadFeedback();
}
function goStep(s) {
  CUR_STEP = Math.max(0, Math.min(3, s));
  [0,1,2,3].forEach(i => {
    document.getElementById(`step${i}`).classList.toggle('active', i === CUR_STEP);
    const node = document.getElementById(`sn-${i}`);
    node.classList.toggle('active', i === CUR_STEP);
    node.classList.toggle('done', i < CUR_STEP);
  });
  document.getElementById('btn-prev').style.visibility = CUR_STEP === 0 ? 'hidden' : 'visible';
  document.getElementById('btn-next').textContent = CUR_STEP === 3 ? t('btn_save_short') : (CUR_STEP === 2 ? t('btn_review') : t('btn_next'));
  document.getElementById('scroll-area').scrollTop = 0;
  evaluateLive();
}
function stepDelta(d) {
  if (CUR_STEP === 3 && d > 0) { saveEncryptedVisit(); return; }
  goStep(CUR_STEP + d);
}

function openAccountSheet() { document.getElementById('acct-modal').classList.add('open'); }
function closeAccountSheet() { document.getElementById('acct-modal').classList.remove('open'); }
function showLockScreen() {
  const el = document.getElementById('lock-screen');
  if (el) el.classList.add('open');
}
function hideLockScreen() {
  const el = document.getElementById('lock-screen');
  if (el) el.classList.remove('open');
}
function quickLogin(u, p) {
  document.getElementById('login-u').value = u;
  document.getElementById('login-p').value = p;
  doLogin();
}
function closeTrackedPrintWindows() {
  while (PRINT_WINDOWS.length) {
    const w = PRINT_WINDOWS.pop();
    try {
      if (w && !w.closed) {
        if (w.document && w.document.body) w.document.body.innerHTML = '';
        if (typeof w.close === 'function') w.close();
      }
    } catch (_) {}
  }
}
async function doLogin() {
  const userEl = document.getElementById('login-u');
  const pwdEl = document.getElementById('login-p');
  const username = userEl.value.trim();
  const password = pwdEl.value;
  pwdEl.value = '';
  const reqSessionGen = SESSION_GEN;
  const loginSeq = ++LOGIN_SEQ;
  const res = await api('/api/auth/login', {
    method:'POST', auth:false,
    body:{ username, password }
  });
  if (reqSessionGen !== SESSION_GEN || loginSeq !== LOGIN_SEQ) return;
  if (!res.ok) { toast(res.data.error || t('toast_login_fail'), 'err'); return; }
  TOKEN = res.data.token; USER = res.data.user;
  LOCKED = false;
  hideLockScreen();
  const r = roleLabel(USER.role);
  document.getElementById('hdr-user').textContent = r;
  document.getElementById('sec-role-txt').textContent = `${r} (${USER.username})`;
  closeAccountSheet();
  clearInterval(IDLE_INT); IDLE_SEC = 900;
  document.getElementById('hdr-timer').style.display = 'inline-block';
  IDLE_INT = setInterval(() => {
    IDLE_SEC -= 1;
    const m = String(Math.floor(Math.max(0, IDLE_SEC)/60)).padStart(2,'0');
    const s = String(Math.max(0, IDLE_SEC)%60).padStart(2,'0');
    document.getElementById('hdr-timer').textContent = `⏱ ${m}:${s}`;
    if (IDLE_SEC <= 0) { logoutNow(); toast(t('toast_idle'), 'info'); }
  }, 1000);
  toast(`${t('toast_signed_in')}: ${r}`, 'ok');
  if (CUR_VIEW === 1) loadPatients();
  if (CUR_VIEW === 2) loadFeedback();
}
function clearClinicalResultsUI() {
  document.getElementById('footer-lsa').textContent = 'LSA-C: --';
  document.getElementById('res-id-tag').textContent = ACTIVE_STUDY_ID || '--';
  const lsaEl = document.getElementById('res-lsa');
  lsaEl.textContent = '--'; lsaEl.className = 'hero-num';
  document.getElementById('res-lsa-sub').textContent = '--';
  const rEl = document.getElementById('res-risk');
  rEl.textContent = '--'; rEl.className = 'hero-num';
  document.getElementById('res-risk-sub').textContent = '--';
  document.getElementById('res-webber').innerHTML = '';
  document.getElementById('res-foci').innerHTML = '';
  document.getElementById('res-save-banner').innerHTML = '';
  document.getElementById('sim-banner').textContent = t('calculating');
  document.getElementById('sim-banner').className = 'banner info';
  document.getElementById('sim-levers').innerHTML = '';
}
function clearTrajectoryUI() {
  SELECTED_ID = null; LAST_TRAJ = null; TRAJ_SEQ += 1;
  document.getElementById('pat-list').textContent = t('login_to_view');
  document.getElementById('traj-card').style.display = 'none';
  document.getElementById('traj-hd').textContent = t('traj_hd');
  document.getElementById('traj-svg').innerHTML = '';
  document.getElementById('traj-tbl').innerHTML = '';
  const btn = document.getElementById('btn-new-visit');
  if (btn) btn.disabled = true;
}
function clearLocalSessionAndLock() {
  SESSION_GEN += 1;
  LOCKED = true;
  LOGIN_SEQ += 1; PAT_SEQ += 1; FB_SEQ += 1;
  TOKEN = null; USER = null;
  clearInterval(IDLE_INT); IDLE_INT = null;
  closeTrackedPrintWindows();
  document.getElementById('login-p').value = '';
  document.getElementById('hdr-user').textContent = t('not_signed_in');
  document.getElementById('hdr-timer').style.display = 'none';
  document.getElementById('sec-role-txt').textContent = t('not_signed_in');
  clearTrajectoryUI();
  document.getElementById('fb-history').innerHTML = '';
  document.getElementById('fb-text').value = '';
  resetAssessmentForm({}, '');
  closeAccountSheet();
  showLockScreen();
}
async function logoutNow() {
  const prevToken = TOKEN;
  const serverLogout = prevToken
    ? api('/api/auth/logout', { method:'POST', auth:false, token:prevToken, body:{} }).catch(() => null)
    : Promise.resolve(null);
  clearLocalSessionAndLock();
  toast(t('toast_signed_out'), 'info');
  await serverLogout;
}

function pickSeg(id, el) {
  document.querySelectorAll(`#${id} .tap-btn`).forEach(x => x.classList.remove('active'));
  el.classList.add('active');
  FORM_DIRTY = true;
  if (id === 'sg-edu') updateMmseHint();
  evaluateLive();
}
function setSegValue(id, val) {
  const btns = document.querySelectorAll(`#${id} .tap-btn`);
  btns.forEach(b => b.classList.toggle('active', b.dataset.val === val));
}
function segVal(id) { const a = document.querySelector(`#${id} .tap-btn.active`); return a ? a.dataset.val : ''; }
function toggleChip(el) { el.classList.toggle('active'); FORM_DIRTY = true; evaluateLive(); }
function bump(id, d, lo, hi) {
  const el = document.getElementById(id);
  el.value = Math.min(hi, Math.max(lo, Math.round((parseFloat(el.value)||0) + d)));
  FORM_DIRTY = true;
  evaluateLive();
}
function bumpScaleTotal(id, d, lo, hi) {
  if (id === 'bi') BI_MANUAL = true;
  if (id === 'gds15') GDS_MANUAL = true;
  const el = document.getElementById(id);
  el.value = Math.min(hi, Math.max(lo, Math.round((parseFloat(el.value)||0) + d)));
  FORM_DIRTY = true;
  renderChecklists();
  evaluateLive();
}
function bumpFloat(id, d, lo, hi) {
  const el = document.getElementById(id);
  el.value = Math.min(hi, Math.max(lo, (parseFloat(el.value)||0) + d)).toFixed(1);
  FORM_DIRTY = true;
  evaluateLive();
}
function bumpTug(d) {
  const el = document.getElementById('tug');
  const v = Math.min(60, Math.max(5, (parseFloat(el.value)||15) + d));
  el.value = v.toFixed(1);
  FORM_DIRTY = true;
  updateTugUI(v);
  evaluateLive();
}
function updateTugUI(v) {
  const disp = document.getElementById('tug-display');
  disp.textContent = `${v.toFixed(1)} s`;
  disp.className = 'watch-digits' + (v >= 15 ? ' danger' : '');
  document.getElementById('tug-status').textContent = v >= 15 ? t('tug_high') : t('tug_ok');
}
let W_START = null, W_INT = null;
function stopAndResetStopwatch() {
  if (W_INT) { clearInterval(W_INT); W_INT = null; }
  W_START = null;
  const btn = document.getElementById('watch-btn');
  if (btn) { btn.textContent = t('watch_start'); btn.classList.remove('running'); }
}
function toggleStopwatch() {
  const btn = document.getElementById('watch-btn');
  if (!W_START) {
    W_START = performance.now();
    btn.textContent = t('watch_stop'); btn.classList.add('running');
    W_INT = setInterval(() => {
      document.getElementById('tug-display').textContent = `${((performance.now() - W_START)/1000).toFixed(1)} s`;
    }, 80);
  } else {
    clearInterval(W_INT); W_INT = null;
    const s = Math.max(5.0, (performance.now() - W_START)/1000);
    W_START = null;
    btn.textContent = t('watch_reset'); btn.classList.remove('running');
    document.getElementById('tug').value = s.toFixed(1);
    FORM_DIRTY = true;
    updateTugUI(s);
    toast(`TUG: ${s.toFixed(1)} s`, s >= 15 ? 'err' : 'ok');
    evaluateLive();
  }
}
function syncScaleStepperLocks() {
  const biOpen = document.getElementById('chk-bi').classList.contains('open');
  const gdsOpen = document.getElementById('chk-gds').classList.contains('open');
  const biM = document.getElementById('bi-minus'), biP = document.getElementById('bi-plus');
  const gdsM = document.getElementById('gds-minus'), gdsP = document.getElementById('gds-plus');
  if (biM) biM.disabled = biOpen;
  if (biP) biP.disabled = biOpen;
  if (gdsM) gdsM.disabled = gdsOpen;
  if (gdsP) gdsP.disabled = gdsOpen;
}
function toggleChecklist(id) {
  const el = document.getElementById(id);
  el.classList.toggle('open');
  const isOpen = el.classList.contains('open');
  syncScaleStepperLocks();
  if (isOpen && id === 'chk-bi' && BI_MANUAL) {
    BI_MANUAL = false;
    document.getElementById('bi').value = computeBiTotal(BI_MAP);
    renderChecklists();
    evaluateLive();
  }
  if (isOpen && id === 'chk-gds' && GDS_MANUAL) {
    GDS_MANUAL = false;
    document.getElementById('gds15').value = computeGdsTotal(GDS_ANS);
    renderChecklists();
    evaluateLive();
  }
}

function renderChecklists() {
  const isZh = LANG === 'zh';
  const gdsQ = isZh ? GDS_Q_ZH : GDS_Q_EN;
  document.getElementById('chk-bi').innerHTML = BI_ITEMS.map(it => `
    <div class="chk-row">
      <span>${isZh ? it.zh : it.en}</span>
      <div class="mini-pills">${it.o.map(v => `<button class="mini-pill ${(!BI_MANUAL && BI_MAP[it.k]===v)?'active':''}" onclick="setBi('${it.k}',${v},this)">${v}</button>`).join('')}</div>
    </div>`).join('');
  document.getElementById('chk-gds').innerHTML = gdsQ.map((q, i) => `
    <div class="chk-row">
      <span>${q}</span>
      <div class="mini-pills">
        <button class="mini-pill ${(!GDS_MANUAL && GDS_ANS[i]===1)?'active':''}" onclick="setGds(${i},1,this)">${t('yes')}</button>
        <button class="mini-pill ${(!GDS_MANUAL && GDS_ANS[i]===0)?'active':''}" onclick="setGds(${i},0,this)">${t('no')}</button>
      </div>
    </div>`).join('');
}
function initChecklists() {
  BI_MANUAL = false; GDS_MANUAL = false;
  document.getElementById('bi').value = computeBiTotal(BI_MAP);
  document.getElementById('gds15').value = computeGdsTotal(GDS_ANS);
  renderChecklists();
  syncScaleStepperLocks();
  renderLsa();
}
function setBi(k, v, el) {
  BI_MANUAL = false; FORM_DIRTY = true;
  BI_MAP[k] = v;
  el.parentElement.querySelectorAll('.mini-pill').forEach(x => x.classList.remove('active'));
  el.classList.add('active');
  document.getElementById('bi').value = computeBiTotal(BI_MAP);
  evaluateLive();
}
function setGds(i, v, el) {
  GDS_MANUAL = false; FORM_DIRTY = true;
  GDS_ANS[i] = v;
  el.parentElement.querySelectorAll('.mini-pill').forEach(x => x.classList.remove('active'));
  el.classList.add('active');
  document.getElementById('gds15').value = computeGdsTotal(GDS_ANS);
  evaluateLive();
}

function renderLsa() {
  const isZh = LANG === 'zh';
  const freqs = isZh
    ? [[1,'<1次/周'],[2,'1-3次'],[3,'4-6次'],[4,'每天']]
    : [[1,'<1/wk'],[2,'1-3/wk'],[3,'4-6/wk'],[4,'Daily']];
  const ind = isZh
    ? [[2.0,'独立 (2.0)'],[1.5,'用辅具 (1.5)'],[1.0,'需协助 (1.0)']]
    : [[2.0,'Independent (2.0)'],[1.5,'Equipment (1.5)'],[1.0,'Personal help (1.0)']];
  document.getElementById('lsa-cards').innerHTML = LSA.map((st, idx) => {
    const m = LSA_META[idx];
    return `
      <div class="lsa-card ${st.reached?'on':''}">
        <div class="lsa-top">
          <div><strong style="font-size:15px;">${isZh ? m.zh : m.en}</strong><div class="sub-txt">${isZh ? m.zhs : m.ens}</div></div>
          <button class="lsa-switch" onclick="toggleLsa(${idx})">${st.reached?t('lsa_yes'):t('lsa_no')}</button>
        </div>
        <div class="lsa-sub">
          <div class="sub-txt" style="margin-bottom:6px; font-weight:700;">${t('lsa_freq_q')}</div>
          <div class="seg-grid seg-4" style="margin-bottom:10px;">
            ${freqs.map(([v,l]) => `<div class="tap-btn ${st.frequency===v?'active':''}" style="min-height:40px;font-size:12.5px;" onclick="setLsa(${idx},'frequency',${v})">${l}</div>`).join('')}
          </div>
          <div class="sub-txt" style="margin-bottom:6px; font-weight:700;">${t('lsa_ind_q')}</div>
          <div class="seg-grid seg-3">
            ${ind.map(([v,l]) => `<div class="tap-btn ${st.independence===v?'active':''}" style="min-height:40px;font-size:12.5px;" onclick="setLsa(${idx},'independence',${v})">${l}</div>`).join('')}
          </div>
        </div>
      </div>`;
  }).join('');
}
function toggleLsa(i) { LSA[i].reached = !LSA[i].reached; FORM_DIRTY = true; renderLsa(); evaluateLive(); }
function setLsa(i, f, v) { LSA[i][f] = v; FORM_DIRTY = true; renderLsa(); evaluateLive(); }
function onStudyIdChange(el) {
  const nextId = el.value.trim();
  if (nextId === ACTIVE_STUDY_ID) return;
  if (ACTIVE_STUDY_ID) {
    if (FORM_DIRTY && typeof window !== 'undefined' && typeof window.confirm === 'function' && !window.confirm(t('confirm_switch_id'))) {
      el.value = ACTIVE_STUDY_ID;
      return;
    }
    resetAssessmentForm({}, nextId);
    if (nextId) evaluateLive();
    return;
  }
  ACTIVE_STUDY_ID = nextId;
  CTX_GEN += 1; EVAL_SEQ += 1; SIM_SEQ += 1;
  document.getElementById('res-id-tag').textContent = nextId || '--';
  if (nextId) evaluateLive();
}
function startNewParticipant() {
  resetAssessmentForm({}, '');
  switchView(0); goStep(0);
  const el = document.getElementById('study_id');
  if (el && typeof el.focus === 'function') el.focus();
}

function optionalFloat(id) {
  const raw = document.getElementById(id).value.trim();
  if (raw === '') return null;
  const n = parseFloat(raw);
  return Number.isFinite(n) ? n : null;
}

function buildRecord() {
  const mIn = parseFloat(document.getElementById('mfes_in').value);
  const mOut = parseFloat(document.getElementById('mfes_out').value);
  const rec = {
    patient_id: document.getElementById('study_id').value.trim(),
    age: parseFloat(document.getElementById('age').value),
    sex: segVal('sg-sex'),
    education: segVal('sg-edu'),
    housing: document.getElementById('chip-stairs').classList.contains('active') ? 'stairs' : 'elevator',
    residence: document.getElementById('chip-rural').classList.contains('active') ? 'rural' : 'urban',
    monthly_income: parseFloat(document.getElementById('monthly_income').value),
    assistive_device: document.getElementById('chip-device').classList.contains('active'),
    fall_history_1yr: document.getElementById('chip-fall').classList.contains('active'),
    nihss: parseFloat(document.getElementById('nihss').value),
    comorbidity_count: parseFloat(document.getElementById('comorbidity_count').value),
    bi: parseFloat(document.getElementById('bi').value),
    tug: parseFloat(document.getElementById('tug').value),
    mmse: parseFloat(document.getElementById('mmse').value),
    gds15: parseFloat(document.getElementById('gds15').value),
    mfes: Array(10).fill(mIn).concat(Array(4).fill(mOut)),
    ssrs: parseFloat(document.getElementById('ssrs').value),
    lsa_levels: LSA.map(x => ({...x}))
  };
  const bmiVal = optionalFloat('bmi');
  if (bmiVal !== null) rec.bmi = bmiVal;
  const durVal = optionalFloat('stroke_duration_months');
  if (durVal !== null) rec.stroke_duration_months = durVal;
  return rec;
}

async function evaluateLive() {
  const isZh = LANG === 'zh';
  const rec = buildRecord();
  const reqId = ++EVAL_SEQ;
  const ctxGen = CTX_GEN;
  const sessionGen = SESSION_GEN;
  const reqStudyId = rec.patient_id;
  const res = await api('/api/evaluate', { method:'POST', auth:false, body:{ lang: apiLang(), record: rec } });
  if (!res.ok || reqId !== EVAL_SEQ || ctxGen !== CTX_GEN || sessionGen !== SESSION_GEN || LOCKED) return;
  if (document.getElementById('study_id').value.trim() !== reqStudyId) return;
  const { profile, foci, risk } = res.data;
  const p = profile.patient;
  document.getElementById('footer-lsa').textContent = `LSA-C: ${p.lsa_total} · ${(risk.predicted_probability*100).toFixed(0)}%`;
  document.getElementById('res-id-tag').textContent = p.patient_id || '';

  const lsaEl = document.getElementById('res-lsa');
  lsaEl.textContent = `${p.lsa_total}`;
  lsaEl.className = 'hero-num ' + (p.restricted ? 'red' : 'green');
  const mobTier = isZh ? p.mobility_tier_zh : p.mobility_tier;
  document.getElementById('res-lsa-sub').textContent = `${mobTier} (M${p.lsa_m}/E${p.lsa_e}/I${p.lsa_i})`;

  const rEl = document.getElementById('res-risk');
  rEl.textContent = `${(risk.predicted_probability*100).toFixed(1)}%`;
  rEl.className = 'hero-num ' + (risk.predicted_probability>=0.7 ? 'red' : (risk.predicted_probability>=0.4 ? 'amber' : 'green'));
  document.getElementById('res-risk-sub').textContent = isZh ? risk.risk_tier_zh : risk.risk_tier;

  const domLbl = {
    physical: t('dom_physical'), cognitive: t('dom_cognitive'), psychological: t('dom_psychological'),
    social: t('dom_social'), environment_financial: t('dom_env')
  };
  document.getElementById('res-webber').innerHTML = Object.entries(profile.domain_burdens).map(([k,v]) => {
    if (v == null) {
      return `<div class="bar-row"><div style="width:94px;font-weight:700;">${domLbl[k]}</div><div class="sub-txt">${t('na_data')}</div></div>`;
    }
    return `<div class="bar-row">
      <div style="width:94px;font-weight:700;">${domLbl[k]}</div>
      <div class="bar-track"><div class="bar-fill ${v>=60?'high':''}" style="width:${v}%"></div></div>
      <div style="width:32px;text-align:right;font-weight:800;">${v}</div>
    </div>`;
  }).join('');

  document.getElementById('res-foci').innerHTML = foci.slice(0,4).map(f => `
    <div style="padding:10px 12px; border-radius:10px; background:#f8fafc; border:1px solid var(--border); margin-bottom:8px;">
      <strong style="color:var(--brand-dark);">${esc(f.priority)} · ${esc(f.domain)}</strong>
      <div class="sub-txt" style="color:var(--text); margin-top:2px;">${esc(f.action)}</div>
    </div>`).join('');

  if (CUR_STEP === 3) runWhatIf();
}

async function runWhatIf() {
  const tug = parseFloat(document.getElementById('sim-tug').value);
  const bi = parseFloat(document.getElementById('sim-bi').value);
  const mfes = parseFloat(document.getElementById('sim-mfes').value);
  const gds15 = parseFloat(document.getElementById('sim-gds').value);
  const ssrs = parseFloat(document.getElementById('sim-ssrs').value);
  document.getElementById('sim-tug-lbl').textContent = `${tug.toFixed(1)} s`;
  document.getElementById('sim-bi-lbl').textContent = `${bi}`;
  document.getElementById('sim-mfes-lbl').textContent = `${mfes.toFixed(1)}`;
  document.getElementById('sim-gds-lbl').textContent = `${gds15}`;
  document.getElementById('sim-ssrs-lbl').textContent = `${ssrs}`;

  const rec = buildRecord();
  const reqId = ++SIM_SEQ;
  const ctxGen = CTX_GEN;
  const sessionGen = SESSION_GEN;
  const reqStudyId = rec.patient_id;
  const res = await api('/api/simulate', {
    method:'POST', auth:Boolean(TOKEN),
    body:{ record: rec, custom_modifications: { tug, bi, mfes, gds15, ssrs } }
  });
  if (!res.ok || reqId !== SIM_SEQ || ctxGen !== CTX_GEN || sessionGen !== SESSION_GEN || LOCKED) return;
  if (document.getElementById('study_id').value.trim() !== reqStudyId) return;
  const c = res.data.custom_scenario;
  const deltaPp = c.delta_modeled_risk_pp;
  const b = document.getElementById('sim-banner');
  b.className = 'banner ' + (deltaPp < -1 ? 'green' : (deltaPp > 1 ? 'amber' : 'info'));
  const sign = deltaPp > 0 ? '+' : '';
  b.innerHTML = `${t('scen_banner_pre')} <strong>${(c.baseline_probability*100).toFixed(1)}% → ${(c.simulated_probability*100).toFixed(1)}%</strong> (Δ <strong>${sign}${deltaPp.toFixed(1)} pp</strong>, ${t('scen_noncausal')})`;

  const scLbl = {
    tug_minus_3s: t('sc_tug'), bi_plus_10: t('sc_bi'), mfes_plus_2: t('sc_mfes'),
    gds15_to_3: t('sc_gds'), ssrs_plus_10: t('sc_ssrs'), combined_tug_bi_mfes_gds_ssrs: t('sc_comb')
  };
  const combined = res.data.scenarios.find(x => x.scenario === 'combined_tug_bi_mfes_gds_ssrs');
  const rows = [...res.data.ranked_modifiable_levers, ...(combined ? [combined] : [])];
  document.getElementById('sim-levers').innerHTML = `<table><tr><th>${t('scen_th1')}</th><th>${t('scen_th2')}</th><th>${t('scen_th3')}</th></tr>` +
    rows.map(s => {
      const dp = s.delta_modeled_risk_pp;
      const sg = dp > 0 ? '+' : '';
      return `<tr><td>${esc(scLbl[s.scenario]||s.scenario)}</td><td>${(s.simulated_probability*100).toFixed(1)}%</td><td><strong>${sg}${dp.toFixed(1)} pp</strong></td></tr>`;
    }).join('') + `</table>`;
}

async function saveEncryptedVisit() {
  if (!TOKEN || LOCKED) { openAccountSheet(); toast(t('toast_need_login'), 'info'); return; }
  const idEl = document.getElementById('study_id');
  const currentId = idEl.value.trim();
  if (currentId !== ACTIVE_STUDY_ID && ACTIVE_STUDY_ID) {
    onStudyIdChange(idEl);
    return;
  }
  const sessionGen = SESSION_GEN;
  const ctxGen = CTX_GEN;
  const res = await api('/api/patients/save', {
    method:'POST',
    body:{
      study_id: currentId,
      visit_date: document.getElementById('visit_date').value,
      visit_label: document.getElementById('visit_label').value,
      record: buildRecord()
    }
  });
  if (sessionGen !== SESSION_GEN || ctxGen !== CTX_GEN || LOCKED || !TOKEN) return;
  if (!res.ok) {
    if (res.data.pii_blocked) {
      document.getElementById('res-save-banner').innerHTML = `<div class="banner red">${t('pii_banner_block')} (${esc((res.data.violations||[]).join(', '))})</div>`;
      toast(t('toast_pii_blocked'), 'err');
    } else {
      toast(`Error (${res.status}): ${res.data.error}`, 'err');
    }
    return;
  }
  const d = res.data;
  ACTIVE_STUDY_ID = d.study_id;
  FORM_DIRTY = false;
  const am = alertMeta(d.alert_level);
  const stTxt = d.longitudinal ? (LANG === 'zh' ? d.longitudinal.status_zh : d.longitudinal.status) : '';
  const msg = d.longitudinal
    ? `${t('save_ok_fu')} = ${d.delta_lsa_prev>=0?'+':''}${d.delta_lsa_prev} (${stTxt})`
    : `${t('save_ok_base')} (${d.study_id} · LSA=${d.lsa_total})`;
  document.getElementById('res-save-banner').innerHTML = `<div class="banner ${d.longitudinal ? am.banner : 'green'}">${esc(msg)}</div>`;
  toast(msg, 'ok');
}

async function testPiiFirewall() {
  if (!TOKEN) { openAccountSheet(); return; }
  const res = await api('/api/patients/save', {
    method:'POST',
    body:{ study_id:'IMMU-PII-TEST', visit_date:document.getElementById('visit_date').value, visit_label:'Test',
           record:{ ...buildRecord(), patientName:'John Doe', phone_number:'138-0013-8000' } }
  });
  if (res.status === 400 && res.data.pii_blocked) {
    toast(t('toast_pii_ok'), 'ok');
  } else {
    toast(`HTTP ${res.status}: ${res.data.error||''}`, 'info');
  }
}

async function openPrintableReport() {
  if (LOCKED) return;
  const rec = buildRecord();
  const sessionGen = SESSION_GEN;
  const ctxGen = CTX_GEN;
  const reqStudyId = rec.patient_id;
  const res = await api('/api/report', { method:'POST', auth:false, body:{ lang: apiLang(), record: rec } });
  if (!res.ok || sessionGen !== SESSION_GEN || ctxGen !== CTX_GEN || LOCKED) return;
  if (document.getElementById('study_id').value.trim() !== reqStudyId) return;
  const w = window.open('', '_blank');
  if (!w) return;
  PRINT_WINDOWS.push(w);
  w.document.write(res.data);
  w.document.close();
}

async function loadPatients() {
  if (!TOKEN || LOCKED) { document.getElementById('pat-list').textContent = t('login_to_view'); return; }
  const sessionGen = SESSION_GEN;
  const reqId = ++PAT_SEQ;
  const res = await api('/api/patients');
  if (sessionGen !== SESSION_GEN || reqId !== PAT_SEQ || LOCKED || !TOKEN) return;
  if (!res.ok) { document.getElementById('pat-list').textContent = res.data.error; return; }
  const list = res.data.patients || [];
  if (!list.length) { document.getElementById('pat-list').textContent = t('no_patients'); return; }
  document.getElementById('pat-list').innerHTML = list.map(p => {
    const am = alertMeta(p.latest_alert_level);
    return `
      <div class="pat-row ${SELECTED_ID===p.study_id?'selected':''}" onclick="openTrajectory('${esc(p.study_id)}')">
        <div>
          <strong style="font-size:15px;">${esc(p.study_id)}</strong>
          <div class="sub-txt">${p.visit_count} ${t('traj_visits')} · ${p.latest_visit_date} · LSA <strong>${p.latest_lsa}</strong></div>
        </div>
        <span class="tag-pill ${am.cls}">${am.label}</span>
      </div>`;
  }).join('');
  if (!SELECTED_ID && list.length) openTrajectory(list[0].study_id);
}

async function openTrajectory(id) {
  if (!TOKEN || LOCKED) return;
  SELECTED_ID = id;
  LAST_TRAJ = null;
  const reqId = ++TRAJ_SEQ;
  const ctxGen = CTX_GEN;
  const sessionGen = SESSION_GEN;
  const newBtn = document.getElementById('btn-new-visit');
  if (newBtn) newBtn.disabled = true;
  document.getElementById('traj-card').style.display = 'block';
  document.getElementById('traj-hd').textContent = `${id} · ${t('loading_traj')}`;
  document.getElementById('traj-svg').innerHTML = '';
  document.getElementById('traj-tbl').innerHTML = '';
  document.querySelectorAll('.pat-row').forEach(el => el.classList.toggle('selected', el.textContent.includes(id)));
  const res = await api(`/api/patients/${encodeURIComponent(id)}/trajectory`);
  if (reqId !== TRAJ_SEQ || ctxGen !== CTX_GEN || sessionGen !== SESSION_GEN || LOCKED || SELECTED_ID !== id || !TOKEN) return;
  if (!res.ok) {
    document.getElementById('traj-hd').textContent = t('traj_hd');
    toast(res.data.error||'Failed', 'err');
    return;
  }
  const d = res.data; LAST_TRAJ = d;
  if (newBtn) newBtn.disabled = false;
  document.getElementById('traj-card').style.display = 'block';
  document.getElementById('traj-hd').textContent = `${d.study_id} (${d.n_visits} ${t('traj_visits')}, ${t('traj_net')} ${d.net_change>=0?'+':''}${d.net_change})`;

  const vs = d.visits || [];
  const W = 620, H = 200, pL = 40, pR = 24, pT = 24, pB = 30;
  const yOf = v => pT + (1 - Math.min(120, Math.max(0, v))/120)*(H-pT-pB);
  const xOf = i => vs.length===1 ? W/2 : pL + (i/(vs.length-1))*(W-pL-pR);
  const pts = vs.map((v,i)=>`${xOf(i).toFixed(1)},${yOf(v.lsa_total).toFixed(1)}`).join(' ');
  const y60 = yOf(60).toFixed(1);
  document.getElementById('traj-svg').innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;background:#f8fbfd;border:1px solid var(--border);border-radius:12px;">
      <line x1="${pL}" y1="${y60}" x2="${W-pR}" y2="${y60}" stroke="#c62828" stroke-dasharray="5 4" stroke-width="1.4"></line>
      <text x="${W-pR-4}" y="${y60-6}" text-anchor="end" font-size="11" fill="#c62828">${t('traj_cut')}</text>
      ${[0,30,60,90,120].map(tk=>`<text x="${pL-8}" y="${yOf(tk)+4}" text-anchor="end" font-size="11" fill="#64748b">${tk}</text>`).join('')}
      <polyline fill="none" stroke="#0d5c75" stroke-width="3" points="${pts}"></polyline>
      ${vs.map((v,i)=>{
        const c = alertMeta(v.alert_level).color;
        const x = xOf(i), y = yOf(v.lsa_total);
        return `<circle cx="${x}" cy="${y}" r="6.5" fill="${c}" stroke="#fff" stroke-width="2"></circle>
                <text x="${x}" y="${y-11}" text-anchor="middle" font-size="12" font-weight="800" fill="${c}">${v.lsa_total}</text>
                <text x="${x}" y="${H-8}" text-anchor="middle" font-size="11" fill="#475569">${v.visit_date}</text>`;
      }).join('')}
    </svg>`;

  document.getElementById('traj-tbl').innerHTML = `<table><tr><th>${t('tbl_date')}</th><th>${t('tbl_lsa')}</th><th>${t('tbl_delta')}</th><th>${t('tbl_status')}</th><th>${t('tbl_risk')}</th></tr>` +
    vs.map(v => {
      const am = alertMeta(v.alert_level);
      return `<tr><td>${v.visit_date}</td><td><strong>${v.lsa_total}</strong></td><td>${v.delta_lsa_prev==null?t('tbl_base'):(v.delta_lsa_prev>=0?'+':'')+v.delta_lsa_prev}</td><td><span class="tag-pill ${am.cls}">${am.label}</span></td><td>${(v.predicted_risk*100).toFixed(0)}%</td></tr>`;
    }).join('') + `</table>`;
  document.querySelectorAll('.pat-row').forEach(el => el.classList.toggle('selected', el.textContent.includes(id)));
}

function resetAssessmentForm(demographics, studyId) {
  CTX_GEN += 1; EVAL_SEQ += 1; SIM_SEQ += 1;
  stopAndResetStopwatch();
  ACTIVE_STUDY_ID = studyId || '';
  FORM_DIRTY = false;
  BI_MANUAL = false;
  GDS_MANUAL = false;
  document.getElementById('study_id').value = ACTIVE_STUDY_ID;
  document.getElementById('visit_date').value = new Date().toISOString().slice(0,10);
  document.getElementById('age').value = (demographics && demographics.age != null) ? demographics.age : 70;
  setSegValue('sg-sex', (demographics && demographics.sex) ? demographics.sex : 'male');
  setSegValue('sg-edu', (demographics && demographics.education) ? demographics.education : 'primary');
  document.getElementById('chip-stairs').classList.toggle('active', (demographics && demographics.housing === 'stairs'));
  document.getElementById('chip-rural').classList.toggle('active', (demographics && demographics.residence === 'rural'));
  document.getElementById('chip-device').classList.remove('active');
  document.getElementById('chip-fall').classList.remove('active');
  document.getElementById('monthly_income').value = (demographics && demographics.monthly_income != null) ? demographics.monthly_income : 3000;
  document.getElementById('nihss').value = 0;
  document.getElementById('comorbidity_count').value = 0;
  document.getElementById('bmi').value = '';
  document.getElementById('stroke_duration_months').value = '';
  // Reset all scales, item maps, checklists, and LSA rings so previous patient's data NEVER bleeds over
  BI_MAP = makeCleanBiMap();
  GDS_ANS = [...GDS_CLEAN];
  document.getElementById('tug').value = '12.0'; updateTugUI(12.0);
  document.getElementById('bi').value = computeBiTotal(BI_MAP);
  document.getElementById('mmse').value = 26;
  document.getElementById('gds15').value = computeGdsTotal(GDS_ANS);
  document.getElementById('mfes_in').value = '9.0';
  document.getElementById('mfes_out').value = '8.0';
  document.getElementById('ssrs').value = 36;
  updateMmseHint();
  renderChecklists();
  syncScaleStepperLocks();
  LSA = LSA_META.map(x => ({level:x.k, reached:false, frequency:1, independence:2.0}));
  renderLsa();
  clearClinicalResultsUI();
}

function startFollowupForSelected() {
  if (!LAST_TRAJ || LAST_TRAJ.study_id !== SELECTED_ID) return;
  resetAssessmentForm(LAST_TRAJ.demographics || {}, LAST_TRAJ.study_id);
  switchView(0); goStep(0);
  toast(`${LAST_TRAJ.study_id}: ${t('toast_loaded_pat')}`, 'ok');
}

function setStars(n) {
  STAR_VAL = n;
  document.querySelectorAll('#star-bar .star-btn').forEach((b, i) => b.classList.toggle('on', i < n));
}
async function submitFeedback() {
  if (!TOKEN || LOCKED) { openAccountSheet(); return; }
  const txt = document.getElementById('fb-text').value.trim();
  if (!txt) { toast(t('toast_fb_empty'), 'err'); return; }
  const sessionGen = SESSION_GEN;
  const res = await api('/api/feedback', {
    method:'POST',
    body:{ category: document.getElementById('fb-cat').value, rating: STAR_VAL, screen_context: 'tablet_bedside_app', comment_text: txt }
  });
  if (sessionGen !== SESSION_GEN || LOCKED || !TOKEN) return;
  if (!res.ok) {
    toast(res.data.pii_blocked ? t('toast_fb_pii') : (res.data.error||'Failed'), 'err');
    return;
  }
  document.getElementById('fb-text').value = '';
  toast(t('toast_fb_ok'), 'ok');
  loadFeedback();
}
async function loadFeedback() {
  if (!TOKEN || LOCKED) return;
  const sessionGen = SESSION_GEN;
  const reqId = ++FB_SEQ;
  const res = await api('/api/feedback');
  if (sessionGen !== SESSION_GEN || reqId !== FB_SEQ || LOCKED || !TOKEN) return;
  if (!res.ok) return;
  const items = res.data.feedback || [];
  document.getElementById('fb-history').innerHTML = items.map(f => `
    <div style="padding:10px 12px; border:1px solid var(--border); border-radius:10px; margin-bottom:8px; background:#fafcfe;">
      <div style="display:flex; justify-content:space-between; font-size:12px;">
        <strong>[${esc(f.category)}] ${'★'.repeat(f.rating)}${'☆'.repeat(5-f.rating)}</strong>
        <span class="sub-txt">${esc(f.actor_username)}</span>
      </div>
      <div style="font-size:13.5px; margin-top:4px;">${esc(f.comment_text)}</div>
    </div>`).join('') || `<div class="sub-txt">${t('fb_empty')}</div>`;
}
async function verifyAuditChain() {
  if (!TOKEN || LOCKED) { openAccountSheet(); return; }
  const sessionGen = SESSION_GEN;
  const res = await api('/api/audit/verify');
  if (sessionGen !== SESSION_GEN || LOCKED || !TOKEN) return;
  const box = document.getElementById('audit-box');
  if (!res.ok) {
    box.className = 'banner red';
    box.textContent = t('audit_deny');
    return;
  }
  const d = res.data;
  box.className = 'banner ' + (d.valid ? 'green' : 'red');
  box.innerHTML = d.valid
    ? `${t('audit_ok')} (${d.total_entries}).<br><span class="mono">HEAD: ${d.latest_hash}</span>`
    : `${t('audit_fail')} (seq=${d.broken_seq}, reason=${esc(d.reason)})`;
}
async function exportDeidDb() {
  if (!TOKEN || LOCKED) { openAccountSheet(); return; }
  const sessionGen = SESSION_GEN;
  const res = await api('/api/cohort/export-db');
  if (sessionGen !== SESSION_GEN || LOCKED || !TOKEN) return;
  if (!res.ok) { toast(t('toast_export_deny'), 'err'); return; }
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([res.data], {type:'text/csv;charset=utf-8;'}));
  a.download = 'lifespacestroke_deidentified_cohort.csv'; a.click();
  toast(t('toast_export_ok'), 'ok');
}

async function bootApp() {
  LANG = detectLang();
  document.getElementById('visit_date').value = new Date().toISOString().slice(0,10);
  initChecklists();
  applyI18n();
  evaluateLive();
  const health = await api('/api/health', { auth:false });
  DEMO_MODE = Boolean(health.ok && health.data && health.data.demo_mode);
  if (DEMO_MODE) {
    document.getElementById('demo-strip').style.display = 'block';
    document.getElementById('demo-role-box').style.display = 'block';
    quickLogin('nurse_demo', 'Nurse#2026!');
  } else {
    document.getElementById('demo-strip').style.display = 'none';
    document.getElementById('demo-role-box').style.display = 'none';
  }
}
bootApp();
</script>
</body>
</html>
"""

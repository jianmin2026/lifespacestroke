"""Tests for the research CLI subcommands and iPad bedside PWA assets."""
from __future__ import annotations
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lifespacestroke.cli import main as cli_main
from lifespacestroke.storage_db import ClinicalRepository
from lifespacestroke.ui_nurse_workbench import INDEX_HTML, PWA_MANIFEST_JSON


class TestCLIAndPWA(unittest.TestCase):
    def test_pwa_manifest_and_pad_wizard_markup(self):
        manifest = json.loads(PWA_MANIFEST_JSON)
        self.assertEqual(manifest["display"], "standalone")
        self.assertIn("LifeSpace", manifest["short_name"])
        self.assertIn('rel="manifest"', INDEX_HTML)
        self.assertIn("apple-mobile-web-app-capable", INDEX_HTML)
        self.assertIn("bottom-nav", INDEX_HTML)
        self.assertIn("step3", INDEX_HTML)
        # P0-5 / P0-3 / P0-7 UI regression guards
        self.assertIn("tag-amber", INDEX_HTML)
        self.assertIn("level === 'amber'", INDEX_HTML)
        self.assertIn("resetAssessmentForm", INDEX_HTML)
        self.assertIn("health.data.demo_mode", INDEX_HTML)
        self.assertNotIn("stroke_duration_months: 18", INDEX_HTML)
        self.assertNotIn("bmi: 24.5", INDEX_HTML)
        self.assertNotIn("nnt_equiv", INDEX_HTML)
        self.assertNotIn("零篡改", INDEX_HTML)

    def test_pwa_bi_gds_defaults_and_reset_prevent_cross_patient_leak(self):
        # Verify initial BI/GDS HTML input values match single-source JS item maps,
        # and resetAssessmentForm() clears BI_MAP/GDS_ANS + re-renders checklists.
        self.assertIn('id="bi" type="number" value="75"', INDEX_HTML)
        self.assertIn('id="gds15" type="number" value="7"', INDEX_HTML)
        self.assertIn("BI_MAP = makeCleanBiMap();", INDEX_HTML)
        self.assertIn("GDS_ANS = [...GDS_CLEAN];", INDEX_HTML)
        self.assertIn("renderChecklists();", INDEX_HTML)

        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js not available in PATH")
        match = re.search(r"<script>(.*)</script>", INDEX_HTML, re.S)
        self.assertIsNotNone(match)
        script = match.group(1)
        harness = r"""
const elems = {};
function makeEl(id) {
  return {
    id, value: '', innerHTML: '', textContent: '', style: {},
    classList: { toggle(){}, add(){}, remove(){}, contains(){ return false; } },
    querySelectorAll(){ return []; },
    parentElement: { querySelectorAll(){ return []; } },
  };
}
global.document = {
  getElementById(id) { if (!elems[id]) elems[id] = makeEl(id); return elems[id]; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  addEventListener() {},
};
global.window = { addEventListener() {}, matchMedia: () => ({ matches: false }), setInterval: () => 0, clearInterval() {} };
global.fetch = async () => ({
  ok: false,
  status: 200,
  headers: { get: () => 'application/json' },
  json: async () => ({ status: 'ok', data: { demo_mode: false } }),
  text: async () => '',
});
""" + script + r"""
initChecklists();
const initBi = Number(document.getElementById('bi').value);
const initGds = Number(document.getElementById('gds15').value);
const dummyEl = { classList: { add(){}, remove(){} }, parentElement: { querySelectorAll(){ return []; } } };
setBi('feeding', 0, dummyEl);
setBi('transfers', 0, dummyEl);
setGds(1, 1, dummyEl);
setGds(11, 1, dummyEl);
const mutatedBi = Number(document.getElementById('bi').value);
const mutatedGds = Number(document.getElementById('gds15').value);
resetAssessmentForm({ age: 68, sex: 'female', education: 'secondary_plus' }, 'PAT-B');
const resetBi = Number(document.getElementById('bi').value);
const resetGds = Number(document.getElementById('gds15').value);
const chkBiHtml = document.getElementById('chk-bi').innerHTML;
const chkGdsHtml = document.getElementById('chk-gds').innerHTML;
// Modifying one item for patient B must NOT pull back patient A's answers
setBi('stairs', 5, dummyEl);
setGds(2, 1, dummyEl);
const afterSingleEditBi = Number(document.getElementById('bi').value);
const afterSingleEditGds = Number(document.getElementById('gds15').value);
console.log(JSON.stringify({
  initBi, initGds, mutatedBi, mutatedGds, resetBi, resetGds,
  afterSingleEditBi, afterSingleEditGds,
  hasChkBi: chkBiHtml.includes('setBi'),
  hasChkGds: chkGdsHtml.includes('setGds'),
}));
"""
        proc = subprocess.run([node, "-e", harness], capture_output=True, text=True, check=True)
        out = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertEqual(out["initBi"], 75)
        self.assertEqual(out["initGds"], 7)
        self.assertEqual(out["mutatedBi"], 55)
        self.assertGreater(out["mutatedGds"], 7)
        self.assertEqual(out["resetBi"], 100)
        self.assertEqual(out["resetGds"], 0)
        self.assertEqual(out["afterSingleEditBi"], 95)
        self.assertEqual(out["afterSingleEditGds"], 1)
        self.assertTrue(out["hasChkBi"])
        self.assertTrue(out["hasChkGds"])

    def test_pwa_seven_language_i18n_completeness_and_switching(self):
        self.assertIn('<html lang="en">', INDEX_HTML)
        self.assertIn('id="lang-select"', INDEX_HTML)
        for code in ("en", "zh", "fr", "de", "es", "ja", "ko"):
            self.assertIn(f'<option value="{code}">', INDEX_HTML)

        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js not available in PATH")
        match = re.search(r"<script>(.*)</script>", INDEX_HTML, re.S)
        self.assertIsNotNone(match)
        script = match.group(1)
        harness = r"""
const elems = {};
function makeEl(id) {
  return {
    id, value: '', innerHTML: '', textContent: '', placeholder: '', style: {},
    classList: { toggle(){}, add(){}, remove(){}, contains(){ return false; } },
    querySelectorAll(){ return []; },
    getAttribute(){ return null; },
    parentElement: { querySelectorAll(){ return []; } },
  };
}
global.document = {
  documentElement: { lang: 'en' },
  title: '',
  getElementById(id) { if (!elems[id]) elems[id] = makeEl(id); return elems[id]; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  addEventListener() {},
};
global.window = { addEventListener() {}, matchMedia: () => ({ matches: false }), setInterval: () => 0, clearInterval() {} };
global.fetch = async () => ({
  ok: false, status: 200,
  headers: { get: () => 'application/json' },
  json: async () => ({ status: 'ok', data: { demo_mode: false } }),
  text: async () => '',
});
""" + script + r"""
const langs = ['en', 'zh', 'fr', 'de', 'es', 'ja', 'ko'];
const enKeys = Object.keys(I18N.en).sort();
const missing = {};
const results = {};
for (const code of langs) {
  const keys = Object.keys(I18N[code] || {});
  missing[code] = enKeys.filter(k => !keys.includes(k));
  setLang(code);
  results[code] = {
    docLang: document.documentElement.lang,
    apiLang: apiLang(),
    title: document.title,
    noteShown: document.getElementById('scale-lang-note').style.display,
    biHasFeeding: document.getElementById('chk-bi').innerHTML.includes('Feeding'),
    biHasZh: document.getElementById('chk-bi').innerHTML.includes('进食'),
  };
}
console.log(JSON.stringify({ missing, results }));
"""
        proc = subprocess.run([node, "-e", harness], capture_output=True, text=True, check=True)
        out = json.loads(proc.stdout.strip().splitlines()[-1])
        for code in ("en", "zh", "fr", "de", "es", "ja", "ko"):
            self.assertEqual(out["missing"][code], [], f"Missing i18n keys for {code}")
            self.assertEqual(out["results"][code]["docLang"], code)
            expected_api = "zh" if code == "zh" else "en"
            self.assertEqual(out["results"][code]["apiLang"], expected_api)
            if code in ("en", "zh"):
                self.assertEqual(out["results"][code]["noteShown"], "none")
            else:
                self.assertEqual(out["results"][code]["noteShown"], "block")
        self.assertTrue(out["results"]["en"]["biHasFeeding"])
        self.assertTrue(out["results"]["zh"]["biHasZh"])
        self.assertTrue(out["results"]["fr"]["biHasFeeding"])
        self.assertTrue(out["results"]["ja"]["biHasFeeding"])

    def test_pwa_patient_context_isolation_stopwatch_and_stale_requests(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js not available in PATH")
        match = re.search(r"<script>(.*)</script>", INDEX_HTML, re.S)
        self.assertIsNotNone(match)
        script = match.group(1)
        harness = r"""
const elems = {};
let clearedIntervals = [];
let nextTimerId = 100;
let confirmAnswer = false;
let pendingFetches = [];
function makeEl(id) {
  const classes = new Set();
  return {
    id, value: id === 'study_id' ? 'PAT-A' : '', innerHTML: '', textContent: '', placeholder: '',
    disabled: false, style: {}, dataset: {},
    classList: {
      toggle(c, force){ if (force === undefined) { if (classes.has(c)) classes.delete(c); else classes.add(c); } else if (force) classes.add(c); else classes.delete(c); },
      add(c){ classes.add(c); },
      remove(c){ classes.delete(c); },
      contains(c){ return classes.has(c); },
    },
    querySelectorAll(){ return []; },
    getAttribute(){ return null; },
    focus(){},
    parentElement: { querySelectorAll(){ return []; } },
  };
}
global.document = {
  documentElement: { lang: 'en' },
  title: '',
  getElementById(id) { if (!elems[id]) elems[id] = makeEl(id); return elems[id]; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  addEventListener() {},
};
global.window = {
  addEventListener() {},
  matchMedia: () => ({ matches: false }),
  confirm: () => confirmAnswer,
};
global.setInterval = () => ++nextTimerId;
global.clearInterval = (id) => { if (id) clearedIntervals.push(id); };
global.setTimeout = () => 0;
global.clearTimeout = () => {};
global.performance = { now: () => 12345 };
global.fetch = (url, opts) => new Promise((resolve) => {
  pendingFetches.push({ url, opts, resolve });
});
function resolveFetch(item, payload, ok = true) {
  item.resolve({
    ok, status: ok ? 200 : 400,
    headers: { get: () => 'application/json' },
    json: async () => payload,
    text: async () => JSON.stringify(payload),
  });
}
""" + script + r"""
(async () => {
  TOKEN = 'tok-1';
  USER = { username: 'nurse_demo', role: 'nurse' };
  initChecklists();
  ACTIVE_STUDY_ID = 'PAT-A';
  document.getElementById('study_id').value = 'PAT-A';
  const dummyEl = { classList: { add(){}, remove(){} }, parentElement: { querySelectorAll(){ return []; } } };

  // 1. Mutate Patient A scales & start stopwatch, then attempt direct Study ID change
  setBi('feeding', 0, dummyEl);
  toggleStopwatch();
  const runningTimerId = W_INT;
  document.getElementById('study_id').value = 'PAT-B';
  confirmAnswer = false;
  onStudyIdChange(document.getElementById('study_id'));
  const cancelledId = document.getElementById('study_id').value;
  const cancelledBi = Number(document.getElementById('bi').value);

  // Now confirm switch to Patient B -> must reset scales AND clear running stopwatch
  document.getElementById('study_id').value = 'PAT-B';
  confirmAnswer = true;
  onStudyIdChange(document.getElementById('study_id'));
  const switchedId = document.getElementById('study_id').value;
  const switchedBi = Number(document.getElementById('bi').value);
  const watchCleared = (W_START === null && W_INT === null && clearedIntervals.includes(runningTimerId));

  // 2. Stale evaluateLive response for PAT-B must NOT overwrite PAT-C after reset
  pendingFetches = [];
  const evalPromise = evaluateLive();
  const staleEvalReq = pendingFetches.shift();
  resetAssessmentForm({}, 'PAT-C');
  resolveFetch(staleEvalReq, {
    profile: { patient: { patient_id: 'PAT-B', lsa_total: 21, restricted: true, mobility_tier: 'Low', mobility_tier_zh: '低', lsa_m: 1, lsa_e: 0, lsa_i: 0 }, domain_burdens: {} },
    foci: [],
    risk: { predicted_probability: 0.99, risk_tier: 'High', risk_tier_zh: '高' },
  });
  await evalPromise;
  const lsaAfterStaleEval = document.getElementById('res-lsa').textContent;

  // 3. Trajectory switch disables New Visit immediately and ignores stale PAT-A response
  pendingFetches = [];
  const pTrajA = openTrajectory('PAT-A');
  const btnDisabledDuringA = document.getElementById('btn-new-visit').disabled;
  const trajReqA = pendingFetches.shift();
  const pTrajB = openTrajectory('PAT-B');
  const trajReqB = pendingFetches.shift();
  const lastTrajClearedDuringSwitch = (LAST_TRAJ === null);
  resolveFetch(trajReqA, { study_id: 'PAT-A', n_visits: 1, net_change: 0, demographics: { age: 88 }, visits: [] });
  await pTrajA;
  const trajAfterStaleA = LAST_TRAJ;
  resolveFetch(trajReqB, { study_id: 'PAT-B', n_visits: 2, net_change: 5, demographics: { age: 66 }, visits: [] });
  await pTrajB;
  const trajAfterFreshB = LAST_TRAJ ? LAST_TRAJ.study_id : null;
  const btnEnabledAfterB = !document.getElementById('btn-new-visit').disabled;

  // 4. Clean-state Study ID switch (after saving A -> FORM_DIRTY=false) must STILL reset A's clinical values
  ACTIVE_STUDY_ID = 'PAT-SAVED';
  FORM_DIRTY = false;
  document.getElementById('study_id').value = 'PAT-SAVED';
  document.getElementById('bi').value = '85';
  document.getElementById('age').value = '74';
  document.getElementById('study_id').value = 'PAT-NEXT';
  onStudyIdChange(document.getElementById('study_id'));
  const cleanSwitchActive = ACTIVE_STUDY_ID;
  const cleanSwitchBi = Number(document.getElementById('bi').value);
  const cleanSwitchAge = Number(document.getElementById('age').value);

  // 5. Loaded existing patient (clean) -> editing Study ID and immediately calling saveEncryptedVisit() must NOT save A under B
  resetAssessmentForm({ age: 82, sex: 'female', education: 'secondary_plus' }, 'PAT-LOAD');
  pendingFetches = [];
  document.getElementById('study_id').value = 'PAT-DIRECT-SAVE';
  await saveEncryptedVisit();
  const saveAttemptedOnMismatch = pendingFetches.some(f => f.url === '/api/patients/save');
  const mismatchResetAge = Number(document.getElementById('age').value);
  const mismatchActive = ACTIVE_STUDY_ID;

  console.log(JSON.stringify({
    cancelledId, cancelledBi, switchedId, switchedBi, watchCleared,
    lsaAfterStaleEval, btnDisabledDuringA, lastTrajClearedDuringSwitch,
    trajAfterStaleA, trajAfterFreshB, btnEnabledAfterB,
    cleanSwitchActive, cleanSwitchBi, cleanSwitchAge,
    saveAttemptedOnMismatch, mismatchResetAge, mismatchActive,
  }));
})();
"""
        proc = subprocess.run([node, "-e", harness], capture_output=True, text=True, check=True)
        out = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertEqual(out["cancelledId"], "PAT-A")
        self.assertEqual(out["cancelledBi"], 65)
        self.assertEqual(out["switchedId"], "PAT-B")
        self.assertEqual(out["switchedBi"], 100)
        self.assertTrue(out["watchCleared"])
        self.assertEqual(out["lsaAfterStaleEval"], "--")
        self.assertTrue(out["btnDisabledDuringA"])
        self.assertTrue(out["lastTrajClearedDuringSwitch"])
        self.assertIsNone(out["trajAfterStaleA"])
        self.assertEqual(out["trajAfterFreshB"], "PAT-B")
        self.assertTrue(out["btnEnabledAfterB"])
        self.assertEqual(out["cleanSwitchActive"], "PAT-NEXT")
        self.assertEqual(out["cleanSwitchBi"], 100)
        self.assertEqual(out["cleanSwitchAge"], 70)
        self.assertFalse(out["saveAttemptedOnMismatch"])
        self.assertEqual(out["mismatchResetAge"], 70)
        self.assertEqual(out["mismatchActive"], "PAT-DIRECT-SAVE")

    def test_pwa_lock_and_sign_out_clears_credentials_and_clinical_dom(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js not available in PATH")
        match = re.search(r"<script>(.*)</script>", INDEX_HTML, re.S)
        self.assertIsNotNone(match)
        script = match.group(1)
        harness = r"""
const elems = {};
const pending = [];
const openedWindows = [];
let downloadClicks = 0;
function makeEl(id) {
  const classes = new Set();
  return {
    id, value: '', innerHTML: '', textContent: '', placeholder: '',
    disabled: false, style: {}, dataset: {},
    classList: {
      toggle(c, force){ if (force === undefined) { if (classes.has(c)) classes.delete(c); else classes.add(c); } else if (force) classes.add(c); else classes.delete(c); },
      add(c){ classes.add(c); },
      remove(c){ classes.delete(c); },
      contains(c){ return classes.has(c); },
    },
    querySelectorAll(){ return []; },
    getAttribute(){ return null; },
    parentElement: { querySelectorAll(){ return []; } },
  };
}
global.document = {
  documentElement: { lang: 'en' },
  title: '',
  getElementById(id) { if (!elems[id]) elems[id] = makeEl(id); return elems[id]; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  addEventListener() {},
  createElement() { return { href: '', download: '', click() { downloadClicks += 1; } }; },
};
global.URL = { createObjectURL: () => 'blob:mock' };
global.Blob = function(parts) { this.parts = parts; };
global.window = {
  addEventListener() {},
  matchMedia: () => ({ matches: false }),
  open() {
    const w = {
      closed: false,
      document: { body: { innerHTML: '' }, write(h) { this.body.innerHTML = h; }, close() {} },
      close() { this.closed = true; },
    };
    openedWindows.push(w);
    return w;
  },
};
global.setInterval = () => 77;
global.clearInterval = () => {};
global.setTimeout = () => 0;
global.clearTimeout = () => {};
global.performance = { now: () => 5000 };
global.fetch = (url, opts) => new Promise((resolve, reject) => {
  pending.push({ url, opts, resolve, reject });
});
function takeReq(url) {
  const idx = pending.findIndex(r => r.url === url);
  if (idx < 0) throw new Error('Missing request for ' + url);
  return pending.splice(idx, 1)[0];
}
function okJson(req, data) {
  req.resolve({
    ok: true, status: 200,
    headers: { get: () => 'application/json' },
    json: async () => data,
    text: async () => JSON.stringify(data),
  });
}
function okText(req, text) {
  req.resolve({
    ok: true, status: 200,
    headers: { get: () => 'text/html' },
    json: async () => ({}),
    text: async () => text,
  });
}
""" + script + r"""
(async () => {
  // 1. Login clears password immediately and hides lock screen
  document.getElementById('login-u').value = 'nurse1';
  document.getElementById('login-p').value = 'SecretPass!2026';
  const loginP = doLogin();
  const pwdClearedBeforeResolve = document.getElementById('login-p').value === '';
  okJson(takeReq('/api/auth/login'), { token: 'tok-live', user: { username: 'nurse1', role: 'nurse' } });
  await loginP;
  const lockedAfterLogin = document.getElementById('lock-screen').classList.contains('open');

  // 2. Open a printable report while unlocked so we verify logout closes and clears it
  ACTIVE_STUDY_ID = 'PAT-99';
  document.getElementById('study_id').value = 'PAT-99';
  const openRepP = openPrintableReport();
  okText(takeReq('/api/report'), '<html><body>PAT-99-REPORT</body></html>');
  await openRepP;
  const firstReportOpenBeforeLogout = openedWindows.length === 1 && !openedWindows[0].closed;

  // 3. Start pending clinical/auth requests (late login, report, patients, feedback, export)
  SELECTED_ID = 'PAT-99';
  LAST_TRAJ = { study_id: 'PAT-99', visits: [] };
  document.getElementById('pat-list').innerHTML = '<div>PAT-99</div>';
  document.getElementById('traj-svg').innerHTML = '<svg>PAT-99</svg>';
  document.getElementById('traj-tbl').innerHTML = '<table>PAT-99</table>';
  document.getElementById('traj-card').style.display = 'block';
  document.getElementById('res-lsa').textContent = '42';
  document.getElementById('login-p').value = 'ResidualPwd!';
  toggleStopwatch();

  const lateLoginP = doLogin();
  const lateLoginReq = takeReq('/api/auth/login');
  const lateReportP = openPrintableReport();
  const lateReportReq = takeReq('/api/report');
  const latePatP = loadPatients();
  const latePatReq = takeReq('/api/patients');
  const lateFbP = loadFeedback();
  const lateFbReq = takeReq('/api/feedback');
  const lateExpP = exportDeidDb();
  const lateExpReq = takeReq('/api/cohort/export-db');

  // 4. Call logoutNow() while /api/auth/logout stays PENDING (never resolves yet)
  const logoutP = logoutNow();
  const logoutReq = takeReq('/api/auth/logout');
  const syncLockedWhileLogoutPending = (
    TOKEN === null && USER === null && LAST_TRAJ === null &&
    document.getElementById('login-p').value === '' &&
    document.getElementById('study_id').value === '' &&
    document.getElementById('traj-svg').innerHTML === '' &&
    document.getElementById('traj-card').style.display === 'none' &&
    document.getElementById('res-lsa').textContent === '--' &&
    W_START === null && W_INT === null &&
    document.getElementById('lock-screen').classList.contains('open') &&
    openedWindows[0].closed === true &&
    openedWindows[0].document.body.innerHTML === ''
  );

  // 5. Resolve all stale/late responses AFTER lock -> NONE may authenticate, render, open window, or download
  okJson(lateLoginReq, { token: 'tok-late', user: { username: 'nurse1', role: 'nurse' } });
  okText(lateReportReq, '<html><body>LATE-REPORT</body></html>');
  okJson(latePatReq, { patients: [{ study_id: 'PAT-LEAK', visit_count: 1, latest_visit_date: '2026-05-01', latest_lsa: 30, latest_alert_level: 'red' }] });
  okJson(lateFbReq, { feedback: [{ category: 'X', rating: 5, actor_username: 'u', comment_text: 'LEAK-FB' }] });
  okText(lateExpReq, 'study_id,lsa_total\nPAT-LEAK,30\n');
  await Promise.all([lateLoginP, lateReportP, latePatP, lateFbP, lateExpP]);

  // Finally reject the hanging logout request to confirm logoutP settles cleanly
  logoutReq.reject(new Error('offline'));
  await logoutP;

  console.log(JSON.stringify({
    pwdClearedBeforeResolve,
    lockedAfterLogin,
    firstReportOpenBeforeLogout,
    syncLockedWhileLogoutPending,
    tokenAfterLate: TOKEN,
    lockOpenAfterLate: document.getElementById('lock-screen').classList.contains('open'),
    windowCountAfterLate: openedWindows.length,
    patListHasLeak: document.getElementById('pat-list').innerHTML.includes('PAT-LEAK'),
    fbHasLeak: document.getElementById('fb-history').innerHTML.includes('LEAK-FB'),
    downloadClicksAfterLate: downloadClicks,
  }));
})();
"""
        proc = subprocess.run([node, "-e", harness], capture_output=True, text=True, check=True)
        out = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertTrue(out["pwdClearedBeforeResolve"])
        self.assertFalse(out["lockedAfterLogin"])
        self.assertTrue(out["firstReportOpenBeforeLogout"])
        self.assertTrue(out["syncLockedWhileLogoutPending"])
        self.assertIsNone(out["tokenAfterLate"])
        self.assertTrue(out["lockOpenAfterLate"])
        self.assertEqual(out["windowCountAfterLate"], 1)
        self.assertFalse(out["patListHasLeak"])
        self.assertFalse(out["fbHasLeak"])
        self.assertEqual(out["downloadClicksAfterLate"], 0)

    def test_pwa_bi_gds_manual_override_and_checklist_mode_sync(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js not available in PATH")
        match = re.search(r"<script>(.*)</script>", INDEX_HTML, re.S)
        self.assertIsNotNone(match)
        script = match.group(1)
        harness = r"""
const elems = {};
function makeEl(id) {
  const classes = new Set();
  return {
    id, value: '', innerHTML: '', textContent: '', placeholder: '',
    disabled: false, style: {}, dataset: {},
    classList: {
      toggle(c, force){ if (force === undefined) { if (classes.has(c)) classes.delete(c); else classes.add(c); } else if (force) classes.add(c); else classes.delete(c); },
      add(c){ classes.add(c); },
      remove(c){ classes.delete(c); },
      contains(c){ return classes.has(c); },
    },
    querySelectorAll(){ return []; },
    getAttribute(){ return null; },
    parentElement: { querySelectorAll(){ return []; } },
  };
}
global.document = {
  documentElement: { lang: 'en' },
  title: '',
  getElementById(id) { if (!elems[id]) elems[id] = makeEl(id); return elems[id]; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  addEventListener() {},
};
global.window = { addEventListener() {}, matchMedia: () => ({ matches: false }) };
global.fetch = async () => ({
  ok: false, status: 200,
  headers: { get: () => 'application/json' },
  json: async () => ({ status: 'ok', data: { demo_mode: false } }),
  text: async () => '',
});
""" + script + r"""
initChecklists();
bumpScaleTotal('bi', 5, 0, 100);
const biAfterManual = Number(document.getElementById('bi').value);
const biHasActiveWhileManual = document.getElementById('chk-bi').innerHTML.includes('mini-pill active');
toggleChecklist('chk-bi');
const biMinusLocked = document.getElementById('bi-minus').disabled;
const biPlusLocked = document.getElementById('bi-plus').disabled;
const biSyncedOnOpen = Number(document.getElementById('bi').value);
const biHasActiveOnOpen = document.getElementById('chk-bi').innerHTML.includes('mini-pill active');
console.log(JSON.stringify({
  biAfterManual, biHasActiveWhileManual, biMinusLocked, biPlusLocked, biSyncedOnOpen, biHasActiveOnOpen,
}));
"""
        proc = subprocess.run([node, "-e", harness], capture_output=True, text=True, check=True)
        out = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertEqual(out["biAfterManual"], 80)
        self.assertFalse(out["biHasActiveWhileManual"])
        self.assertTrue(out["biMinusLocked"])
        self.assertTrue(out["biPlusLocked"])
        self.assertEqual(out["biSyncedOnOpen"], 75)
        self.assertTrue(out["biHasActiveOnOpen"])

    def test_verify_audit_rejects_missing_path_without_creating_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "missing" / "clinical.db"
            with redirect_stderr(io.StringIO()) as error, self.assertRaises(SystemExit) as exc:
                cli_main(["verify-audit", "--db", str(db)])
            self.assertNotEqual(exc.exception.code, 0)
            self.assertIn("Database file not found", error.getvalue())
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_verify_audit_reads_without_key_or_sidecar_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "audit #1?.db"
            repo = ClinicalRepository(db, master_key=bytes(range(32)))
            repo.append_audit("tester", "admin", "TEST", "record", "ONE")
            before = db.read_bytes(), db.stat().st_mtime_ns
            with redirect_stdout(io.StringIO()) as output:
                cli_main(["verify-audit", "--db", str(db)])
            self.assertEqual(json.loads(output.getvalue())["total_entries"], 1)
            self.assertEqual((db.read_bytes(), db.stat().st_mtime_ns), before)
            self.assertEqual(list(Path(tmp).iterdir()), [db])

    def test_cli_benchmark_recalibrate_simulate_and_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # 1. Benchmark CLI
            buf = io.StringIO()
            with redirect_stdout(buf):
                cli_main(["benchmark", "--outer-splits", "3", "--inner-splits", "2", "--n-bootstrap", "20", "--out-dir", str(tmp_path / "bench")])
            bench = json.loads(buf.getvalue())
            self.assertEqual(bench["n_samples"], 450)
            self.assertEqual(len(bench["models"]), 4)
            self.assertTrue((tmp_path / "bench" / "nested_cv_benchmark.csv").is_file())

            # 2. Recalibrate CLI
            out_model = tmp_path / "recal.json"
            buf = io.StringIO()
            with redirect_stdout(buf):
                cli_main(["recalibrate", "--method", "logistic_recalibration", "--out-model", str(out_model)])
            recal = json.loads(buf.getvalue())
            self.assertLess(recal["after_metrics"]["brier"], recal["before_metrics"]["brier"])
            self.assertTrue(out_model.is_file())

            # 3. Simulate CLI
            buf = io.StringIO()
            with redirect_stdout(buf):
                cli_main(["simulate", "--model", str(out_model), "--tug", "12.0", "--mfes", "9.5", "--gds15", "2"])
            sim = json.loads(buf.getvalue())
            self.assertGreater(sim["custom_scenario"]["arr"], 0.0)

            # 4. Verify-audit & export-db CLI
            db_path = tmp_path / "clinical.db"
            repo = ClinicalRepository(db_path, demo_mode=True)
            repo.seed_demo_longitudinal_patients({"username": "system", "role": "admin"})
            buf = io.StringIO()
            with redirect_stdout(buf):
                cli_main(["verify-audit", "--db", str(db_path)])
            audit = json.loads(buf.getvalue())
            self.assertTrue(audit["valid"])
            self.assertGreaterEqual(audit["total_entries"], 8)

            out_csv = tmp_path / "deid.csv"
            buf = io.StringIO()
            command = ["export-db", "--db", str(db_path), "--username", "researcher_demo",
                       "--password", "Research#2026!", "--out", str(out_csv)]
            with redirect_stdout(buf):
                cli_main(command)
            self.assertEqual(json.loads(buf.getvalue())["exported_rows"], 0)
            self.assertIn("synthetic_demo", out_csv.read_text())
            with redirect_stdout(io.StringIO()) as output:
                cli_main([*command, "--include-synthetic"])
            self.assertEqual(json.loads(output.getvalue())["exported_rows"], 3)
            self.assertEqual([row.split(",")[-1] for row in out_csv.read_text().splitlines()[1:]], ["1"] * 3)

    def test_init_admin_cli_bootstraps_once_without_printing_password(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "clinical.db"
            password = "Strong CLI fixture password!"
            command = ["init-admin", "--db", str(path), "--username", "CLI-ADMIN",
                       "--password", password, "--department", "Ward 4"]
            with redirect_stdout(io.StringIO()) as output:
                cli_main(command)
            self.assertNotIn(password, output.getvalue())
            public = json.loads(output.getvalue())
            self.assertEqual((public["role"], public["department"]), ("admin", "Ward 4"))
            repo = ClinicalRepository(path)
            self.assertEqual(repo.authenticate("CLI-ADMIN", password), public)
            with redirect_stderr(io.StringIO()) as error, self.assertRaises(SystemExit):
                cli_main(command)
            self.assertIn("Users already exist", error.getvalue())
            self.assertNotIn(password, error.getvalue())

    def test_cli_screens_csv_and_patient_json_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "patients.csv"
            source.write_text("patientName,age\nprivate,60\n")
            patient = Path(tmp) / "patient.json"
            patient.write_text('{"patientName":"private"}')
            out = str(Path(tmp) / "output")
            for command in (["batch-score", str(source), "--out", out],
                            ["benchmark", "--input", str(source), "--out-dir", out],
                            ["recalibrate", "--external", str(source), "--out-model", out],
                            ["recalibrate", "--validation", str(source), "--out-model", out],
                            ["simulate", "--patient-json", str(patient)]):
                with self.subTest(command=command), redirect_stderr(io.StringIO()) as error, self.assertRaises(SystemExit) as caught:
                    cli_main(command)
                self.assertNotEqual(caught.exception.code, 0)
                self.assertIn("PII", json.loads(error.getvalue())["error"])
                self.assertNotIn("private", error.getvalue())
                self.assertFalse(Path(out).exists())

    def test_cli_recalibration_reports_heldout_cohort(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            update, heldout = root / "update.csv", root / "heldout.csv"
            update.write_text("age,bi,lsa_restricted\n60,90,0\n75,55,1\n")
            heldout.write_text("age,bi,lsa_restricted\n65,85,0\n67,65,1\n73,45,1\n")
            with redirect_stdout(io.StringIO()) as output:
                cli_main(["recalibrate", "--method", "intercept_only", "--external", str(update),
                          "--validation", str(heldout), "--out-model", str(root / "updated.json")])
            result = json.loads(output.getvalue())
            for key in ("heldout_before_metrics", "heldout_after_metrics"):
                self.assertEqual(result[key]["evaluation_scope"], "heldout_evaluation_set")
                self.assertEqual((result[key]["n_samples"], result[key]["n_events"]), (3, 2))

    def test_password_stdin_for_admin_and_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "clinical.db")
            for command in (["init-admin"], ["export-db", "--out", str(Path(tmp) / "export.csv")]):
                with patch("sys.stdin", io.StringIO("Strong test password!\n")), redirect_stdout(io.StringIO()) as out:
                    cli_main([*command, "--db", path, "--username", "local", "--password-stdin"])
                self.assertNotIn("Strong test password!", out.getvalue())

    def test_app_cli_passes_demo_and_network_opt_ins(self):
        with patch("lifespacestroke.cli.run_server") as server:
            cli_main(["app"])
            self.assertIsNone(server.call_args.kwargs["demo_mode"])
            self.assertFalse(server.call_args.kwargs["allow_non_loopback"])
            cli_main(["app", "--host", "0.0.0.0", "--demo", "--allow-non-loopback"])
            self.assertTrue(server.call_args.kwargs["demo_mode"])
            self.assertTrue(server.call_args.kwargs["allow_non_loopback"])



if __name__ == "__main__":
    unittest.main()

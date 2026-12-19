"""Comprehensive unit and integration test suite for lifespacestroke."""
from __future__ import annotations
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lifespacestroke import (
    score_lsa,
    evaluate_lsa_change,
    score_barthel,
    score_tug,
    score_mmse,
    score_gds15,
    score_mfes,
    score_ssrs,
    score_patient_record,
    score_cohort_dataframe,
    build_webber_profile,
    generate_nursing_foci,
    plot_patient_conical_profile,
    render_clinical_report_html,
    estimate_sample_size,
    build_univariate_table,
    fit_and_validate_model,
    predict_individual_risk,
    save_model_bundle,
    load_model_bundle,
    plot_validation_panel,
    generate_demo_cohort,
)
from lifespacestroke.cli import DEFAULT_PREDICTORS
from lifespacestroke.webapp import AppState, handle_api_request


class TestLSAScoring(unittest.TestCase):
    def test_maximum_and_zero_lsa(self):
        full = [{"level": k, "reached": True, "frequency": 4, "independence": 2.0} for k in range(1, 6)]
        res = score_lsa(full)
        self.assertEqual(res["lsa_total"], 120.0)
        self.assertEqual((res["lsa_m"], res["lsa_e"], res["lsa_i"]), (5, 5, 5))
        self.assertFalse(res["restricted"])

        zero = [{"level": k, "reached": False} for k in range(1, 6)]
        res0 = score_lsa(zero)
        self.assertEqual(res0["lsa_total"], 0.0)
        self.assertTrue(res0["restricted"])

    def test_exact_hand_calculated_and_boundary_60(self):
        # L1: 1*4*2=8, L2: 2*4*2=16, L3: 3*4*1.5=18, L4: 4*3*1.5=18, L5: 0 => total = 60.0
        lvls = [
            {"level": 1, "reached": True, "frequency": 4, "independence": 2.0},
            {"level": 2, "reached": True, "frequency": 4, "independence": 2.0},
            {"level": 3, "reached": True, "frequency": 4, "independence": 1.5},
            {"level": 4, "reached": True, "frequency": 3, "independence": 1.5},
            {"level": 5, "reached": False},
        ]
        res_inc = score_lsa(lvls, cutoff=60.0, inclusive_cutoff=True)
        res_lt = score_lsa(lvls, cutoff=60.0, inclusive_cutoff=False)
        self.assertEqual(res_inc["lsa_total"], 60.0)
        self.assertEqual((res_inc["lsa_m"], res_inc["lsa_e"], res_inc["lsa_i"]), (4, 4, 2))
        self.assertTrue(res_inc["boundary_at_cutoff"])
        self.assertTrue(res_inc["restricted"])
        self.assertFalse(res_lt["restricted"])

    def test_longitudinal_mcid_and_high_risk_decline(self):
        r1 = evaluate_lsa_change(68.0, 56.0)
        self.assertEqual(r1["delta_lsa"], -12.0)
        self.assertTrue(r1["mcid_decline"])
        self.assertTrue(r1["high_risk_decline"])
        self.assertEqual(r1["alert_level"], "red")

        r2 = evaluate_lsa_change(50.0, 58.0)
        self.assertEqual(r2["alert_level"], "green")


class TestClinicalScales(unittest.TestCase):
    def test_mmse_education_stratified_cutoffs(self):
        self.assertTrue(score_mmse(17, "illiterate")["cognitive_impairment"])
        self.assertFalse(score_mmse(18, "illiterate")["cognitive_impairment"])
        self.assertTrue(score_mmse(20, "primary")["cognitive_impairment"])
        self.assertFalse(score_mmse(21, "primary")["cognitive_impairment"])
        self.assertTrue(score_mmse(24, "secondary_plus")["cognitive_impairment"])
        self.assertFalse(score_mmse(25, "secondary_plus")["cognitive_impairment"])

    def test_gds15_reverse_scoring(self):
        # All 0 ("No"): only the 5 reverse items (1,5,7,11,13) score 1 => total = 5 (Depressive symptoms)
        res = score_gds15([0] * 15)
        self.assertEqual(res["gds15_total"], 5)
        self.assertTrue(res["gds15_positive"])
        # All positive mood (reverse items=1, others=0) => total = 0 (Normal)
        optimal = [1 if i in {1, 5, 7, 11, 13} else 0 for i in range(1, 16)]
        self.assertEqual(score_gds15(optimal)["gds15_total"], 0)

    def test_mfes_indoor_outdoor_split(self):
        items = [9.0] * 10 + [4.0] * 4  # indoor=9.0, outdoor=4.0, overall=7.57 (<8 fear)
        res = score_mfes(items)
        self.assertEqual(res["mfes_indoor_mean"], 9.0)
        self.assertEqual(res["mfes_outdoor_mean"], 4.0)
        self.assertEqual(res["mfes_indoor_outdoor_gap"], 5.0)
        self.assertTrue(res["fear_of_falling"])

    def test_ssrs_three_dimensions(self):
        res = score_ssrs({
            "item1": 3, "item2": 4, "item3": 2, "item4": 3, "item5": 12,
            "item6": ["spouse", "children", "friends"],
            "item7": ["spouse", "children"],
            "item8": 3, "item9": 2, "item10": 2,
        })
        self.assertEqual(res["ssrs_objective"], 9.0)     # 4 + 3 + 2
        self.assertEqual(res["ssrs_subjective"], 20.0)   # 3 + 2 + 3 + 12
        self.assertEqual(res["ssrs_utilization"], 7.0)   # 3 + 2 + 2
        self.assertEqual(res["ssrs_total"], 36.0)
        self.assertFalse(res["ssrs_low"])

    def test_barthel_and_tug(self):
        bi = score_barthel({
            "feeding": 10, "bathing": 5, "grooming": 5, "dressing": 10, "bowels": 10,
            "bladder": 10, "toilet": 10, "transfers": 15, "mobility": 15, "stairs": 5,
        })
        self.assertEqual(bi["bi_total"], 95.0)
        self.assertTrue(score_tug(15.0)["tug_impaired"])
        self.assertFalse(score_tug(14.9)["tug_impaired"])


class TestClinicalWorkflowAndPrediction(unittest.TestCase):
    def test_sample_size_matches_opening_report(self):
        ss = estimate_sample_size(n_predictors=22, prevalence=0.651, epv=10.0, attrition_rate=0.10)
        self.assertEqual(ss["min_sample_protocol_formula"], 376)  # ceil(220/0.651/0.9) = 376 (exact math; opening report rounded intermediate step)
        self.assertGreater(ss["min_sample_minority_event_conservative"], ss["min_sample_protocol_formula"])

    def test_end_to_end_profile_model_and_serialization(self):
        df = generate_demo_cohort(n=450, seed=2026)
        scored_batch = score_cohort_dataframe(df)
        self.assertEqual(scored_batch["qc"]["n_rows"], 450)
        self.assertGreater(scored_batch["qc"]["lsa_restricted_rate_pct"], 45.0)

        uni = build_univariate_table(df, "lsa_restricted", DEFAULT_PREDICTORS)
        self.assertGreaterEqual(len(uni), 15)

        fit = fit_and_validate_model(df, "lsa_restricted", DEFAULT_PREDICTORS, split_mode="temporal", n_bootstrap=60)
        bundle = fit["model_bundle"]
        self.assertTrue(bundle["leakage_guard"]["imputation_fit_on_train_only"])
        self.assertGreater(bundle["validation_metrics"]["test_auc"], 0.75)

        with tempfile.TemporaryDirectory() as tmp:
            mpath = save_model_bundle(bundle, Path(tmp) / "model.json")
            reloaded = load_model_bundle(mpath)
            self.assertEqual(reloaded["selected_features"], bundle["selected_features"])

            patient = score_patient_record({
                "patient_id": "TEST-01", "age": 74, "sex": "male", "education": "primary",
                "housing": "stairs", "residence": "rural", "monthly_income": 1800,
                "assistive_device": True, "fall_history_1yr": True, "nihss": 7,
                "comorbidity_count": 3, "bmi": 23.8, "bi": 70, "tug": 18.2,
                "mmse": 18, "gds15": 8, "mfes": [8.5]*10 + [4.5]*4, "ssrs": 20,
                "lsa_levels": [
                    {"level": 1, "reached": True, "frequency": 4, "independence": 1.5},
                    {"level": 2, "reached": True, "frequency": 3, "independence": 1.5},
                    {"level": 3, "reached": True, "frequency": 1, "independence": 1.0},
                    {"level": 4, "reached": False},
                    {"level": 5, "reached": False},
                ],
            })
            prof = build_webber_profile(patient)
            foci = generate_nursing_foci(prof, lang="zh")
            self.assertGreaterEqual(len(foci), 4)
            risk = predict_individual_risk({
                "age": 74, "bi": 70, "tug": 18.2, "mmse": 18, "gds15": 8, "mfes": 7.36, "ssrs": 20,
                "housing_stairs": 1, "fall_history_1yr": 1, "nihss": 7,
            }, reloaded)
            self.assertGreater(risk["predicted_probability"], 0.5)

            html = render_clinical_report_html(prof, risk_prediction=risk, lang="zh")
            self.assertIn("TEST-01", html)
            fig_prof = plot_patient_conical_profile(prof, Path(tmp) / "profile.png")
            fig_val = plot_validation_panel(fit, Path(tmp) / "val.png")
            self.assertGreater(fig_prof.stat().st_size, 10000)
            self.assertGreater(fig_val.stat().st_size, 10000)

    def test_offline_webapp_endpoints(self):
        code, body, _ = handle_api_request("/api/health", {})
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body.decode())["offline"])

        payload = {
            "lang": "en",
            "baseline_lsa": 35.0,
            "record": {
                "patient_id": "WEB-1", "age": 70, "sex": "female", "education": "primary",
                "housing": "stairs", "residence": "urban", "monthly_income": 2500,
                "assistive_device": True, "fall_history_1yr": False, "nihss": 5,
                "comorbidity_count": 2, "bmi": 24.0, "bi": 80, "tug": 16.0, "mmse": 21,
                "gds15": 6, "mfes": [8.5] * 10 + [4.5] * 4, "ssrs": 26,
                "lsa_levels": [
                    {"level": 1, "reached": True, "frequency": 4, "independence": 2.0},
                    {"level": 2, "reached": True, "frequency": 3, "independence": 1.5},
                    {"level": 3, "reached": True, "frequency": 2, "independence": 1.0},
                    {"level": 4, "reached": False}, {"level": 5, "reached": False},
                ],
            },
        }
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        isolated = AppState(db_path=Path(tmp.name) / "offline.db", demo_mode=False)
        code, body, _ = handle_api_request("/api/evaluate", payload, state=isolated)
        self.assertEqual(code, 200)
        out = json.loads(body.decode())
        self.assertEqual(out["profile"]["patient"]["lsa_total"], 23.0)
        self.assertTrue(out["longitudinal"]["high_risk_decline"])
        self.assertEqual(out["profile"]["patient"]["mfes_indoor_mean"], 8.5)
        self.assertEqual(out["profile"]["patient"]["mfes_outdoor_mean"], 4.5)
        self.assertIn("predicted_probability", out["risk"])

        code, html_bytes, _ = handle_api_request("/api/report", payload, state=isolated)
        self.assertEqual(code, 200)
        self.assertIn("WEB-1", html_bytes.decode("utf-8"))

        code, tpl_bytes, _ = handle_api_request("/api/template", {})
        self.assertEqual(code, 200)
        self.assertIn("patient_id", tpl_bytes.decode("utf-8"))

        code, batch_bytes, _ = handle_api_request("/api/batch-score", {"csv_text": "", "inclusive_cutoff": True})
        self.assertEqual(code, 200)
        batch_out = json.loads(batch_bytes.decode())
        self.assertEqual(batch_out["qc"]["n_rows"], 450)
        self.assertEqual(len(batch_out["preview"]), 10)

        with tempfile.TemporaryDirectory() as directory:
            state = AppState(db_path=Path(directory) / "test.db", demo_mode=False)
            state.repo.bootstrap_admin("TEST-ADMIN", "Test fixture password!", "Test ward")
            code, login_bytes, _ = handle_api_request(
                "/api/auth/login", {"username": "TEST-ADMIN", "password": "Test fixture password!"}, state=state,
            )
            self.assertEqual(code, 200)
            headers = {"Authorization": "Bearer " + json.loads(login_bytes)["token"]}
            training = {"split_mode": "temporal", "csv_text": ""}
            self.assertEqual(handle_api_request("/api/train", training, state=state)[0], 401)
            code, train_bytes, _ = handle_api_request("/api/train", training, headers, state=state)
            self.assertEqual(code, 200, train_bytes)
            bundle = json.loads(train_bytes)["model_bundle"]
            self.assertGreater(bundle["validation_metrics"]["test_auc"], 0.75)

            code, exp_bytes, _ = handle_api_request("/api/export-model", {}, headers, "GET", state)
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(exp_bytes), bundle)
            self.assertEqual(handle_api_request("/api/load-model", bundle, state=state)[0], 401)
            code, load_bytes, _ = handle_api_request("/api/load-model", bundle, headers, state=state)
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(load_bytes)["model_bundle"], bundle)


if __name__ == "__main__":
    unittest.main()

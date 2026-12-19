"""Exercise real crypto, transactional persistence, clinical analytics and HTTP routes."""

from __future__ import annotations

import base64
import errno
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from hashlib import pbkdf2_hmac, sha256
from http.client import HTTPConnection, HTTPResponse
from http.server import HTTPServer
from io import StringIO
import json
import os
from pathlib import Path
import socket
import sqlite3
import stat
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import numpy as np
import pandas as pd
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from scipy.special import expit
from sklearn.impute import SimpleImputer
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lifespacestroke import (
    AuthError, ClinicalRepository, FieldCipher, PIIDetectedError, PermissionDeniedError,
    ROLE_PERMISSIONS, SessionManager, benchmark_prediction_models, build_webber_profile,
    evaluate_input_scenarios, fit_and_validate_model, generate_demo_cohort, generate_nursing_foci,
    render_clinical_report_html, score_lsa, score_ssrs, hash_password, plot_patient_conical_profile, predict_individual_risk, recalibrate_model_bundle,
    score_cohort_dataframe, score_patient_record, simulate_rehab_interventions,
    validate_no_pii, validate_study_id, verify_password,
)
from lifespacestroke.prediction_model import DEFAULT_PREDICTORS, estimate_sample_size
from lifespacestroke.webapp import MAX_REQUEST_BODY_BYTES, AppState, handle_api_request, make_handler, run_server


NURSE = {"username": "nurse_demo", "role": "nurse"}
ADMIN = {"username": "admin_demo", "role": "admin"}
RESEARCHER = {"username": "researcher_demo", "role": "researcher"}
DEMO_PASSWORDS = {"nurse": "Nurse#2026!", "admin": "Admin#2026!", "researcher": "Research#2026!"}
KEY = bytes(range(32))
BUNDLE = {
    "model_name": "Synthetic verification equation",
    "intercept_raw": 2.0,
    "selected_features": ["bi", "tug", "mfes", "gds15", "ssrs"],
    "coefficients_raw": {"bi": -0.025, "tug": 0.06, "mfes": -0.18, "gds15": 0.10, "ssrs": -0.02},
    "train_medians": {"bi": 75.0, "tug": 17.0, "mfes": 7.0, "gds15": 4.0, "ssrs": 30.0},
}
FEATURES = {"bi": 75.0, "tug": 17.0, "mfes": 7.0, "gds15": 5.0, "ssrs": 29.0, "age": 74}


def shifted_cohort() -> pd.DataFrame:
    rng = np.random.default_rng(129)
    bi = rng.uniform(5, 100, 1200)
    bi[::13] = np.nan
    lp = 2.0 - 0.025 * np.nan_to_num(bi, nan=75.0)
    return pd.DataFrame({"bi": bi, "lsa_restricted": rng.binomial(1, expit(-1.0 + 1.7 * lp))})


class SecurityTests(unittest.TestCase):
    def test_screen_scientific_notation_before_numeric_inference(self):
        for cell in ("1.3800138e10", "110105194912310021E0"):
            with self.assertRaises(PIIDetectedError):
                validate_no_pii([cell])
        for cell in ("1.38e-10", "1.23e99999999999999999", "1e" + "9" * 100):
            validate_no_pii([cell])

    def test_key_file_without_fchmod(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ), patch.object(os, "fchmod", create=True):
            os.environ.pop("LIFESPACE_MASTER_KEY", None)
            del os.fchmod
            key = Path(tmp) / "cipher.key"
            with patch.object(os, "chmod", wraps=os.chmod) as chmod:
                cipher = FieldCipher.from_key_file(key)
            chmod.assert_called_with(key, 0o600)
            self.assertEqual(cipher.decrypt_json(cipher.encrypt_json({"x": 1}, "aad"), "aad"), {"x": 1})

    def test_study_id_validates_ascii_boundaries_and_sensitive_ids(self):
        for allowed in ("A_1", "IMMU-2026-001", "A" * 32):
            self.assertEqual(validate_study_id(allowed), allowed)
        for invalid in ("", "AB", "A" * 33, "A A", "A_1\n", "患者甲", "13800138000", "11010519491231002X",
                        "123456789012345678", "a@example.test", "-AB", None):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_study_id(invalid)

    def test_nested_pii_reports_paths_without_sensitive_values(self):
        sensitive = {"line": "Mobile +86 13800138000", "emailish": "a@example.test",
                     "id": "code 11010519491231002x", "PaTiEnT_NaMe": "Private Person",
                     "病案号": "hidden"}
        with self.assertRaises(PIIDetectedError) as caught:
            validate_no_pii({"history": [{}, sensitive]})
        self.assertEqual(caught.exception.violations, [f"root.history[1].{key}" for key in sensitive])
        for value in sensitive.values():
            self.assertNotIn(value, str(caught.exception))
        with self.assertRaises(PIIDetectedError) as caught_key:
            validate_no_pii({"a@example.test": False})
        self.assertEqual(caught_key.exception.violations, ["root[key#0]"])
        validate_no_pii({"study_id": "IMMU-2026-001", "notes": ["exercise", "复诊"], "age": 70})

    def test_all_forbidden_fields_and_embedded_ids(self):
        keys = (
            "name patient_name full_name real_name surname given_name 姓名 患者姓名 phone mobile telephone "
            "tel 手机号 电话 联系电话 id_card id_number national_id ssn 身份证 身份证号 address home_address "
            "住址 家庭住址 email e_mail 邮箱 mrn hospital_mrn inpatient_no 住院号 病案号 医保号"
        ).split()
        with self.assertRaises(PIIDetectedError) as caught:
            validate_no_pii(dict.fromkeys(keys))
        self.assertEqual(len(caught.exception.violations), len(keys))
        with self.assertRaises(PIIDetectedError):
            validate_no_pii({"measure": 13800138000})

    def test_integer_float_pii_uses_identifier_screening(self):
        for value in (13800138000.0, 110105491231002.0):
            with self.subTest(value=value):
                with self.assertRaises(PIIDetectedError) as caught:
                    validate_no_pii({"measurements": [value]})
                self.assertEqual(caught.exception.violations, ["root.measurements[0]"])
        validate_no_pii([70.0, 17.5, 11.164932120302067, 1.3800138e-11,
                         float("nan"), float("inf"), -float("inf")])

    def test_identifier_keys_normalize_camel_case_whitespace_and_separators(self):
        keys = ("patientName", "patient_name", "phoneNumber", "phone_number", "mobilePhone",
                "idCard", "homeAddress", "hospitalMrn", "fullName", "inpatientNo", " \tPaTiEnT - NAME ")
        for key in keys:
            with self.subTest(key=key), self.assertRaises(PIIDetectedError) as caught:
                validate_no_pii({"nested": [{key: "Protected Fixture"}]})
            self.assertNotIn("Protected Fixture", str(caught.exception))

    def test_legacy_id_and_formatted_mobile_in_values(self):
        for sample in ("110105491231002", 110105491231002, "138-0013-8000", "138 0013 8000"):
            with self.subTest(sample=sample), self.assertRaises(PIIDetectedError) as caught:
                validate_no_pii({"notes": [sample]})
            self.assertNotIn(str(sample), str(caught.exception))
        validate_no_pii({"notes": "Allowed pseudonym CASE-001"})

    def test_pbkdf2_format_salt_and_verification(self):
        first = hash_password("correct 口令")
        second = hash_password("correct 口令")
        algorithm, iterations, salt, key = first.split("$")
        self.assertEqual((algorithm, iterations), ("pbkdf2_sha256", "200000"))
        self.assertEqual(bytes.fromhex(key), pbkdf2_hmac("sha256", "correct 口令".encode(), bytes.fromhex(salt), 200_000))
        self.assertNotEqual(salt, second.split("$")[2])
        self.assertTrue(verify_password("correct 口令", first))
        self.assertFalse(verify_password("wrong", first))
        for damaged in ("bad", first.replace("200000", "zero"), first.replace(salt, "0Z"), first[:-10]):
            self.assertFalse(verify_password("correct 口令", damaged))

    def test_key_file_reuse_permissions_and_environment_formats(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "new" / "secret.key"
            with patch.dict(os.environ, {"LIFESPACE_MASTER_KEY": KEY.hex()}):
                env_blob = FieldCipher.from_key_file(path).encrypt_json({"a": 1}, "env")
                self.assertFalse(path.exists())
            with patch.dict(os.environ, {"LIFESPACE_MASTER_KEY": base64.b64encode(KEY).decode()}):
                self.assertEqual(FieldCipher.from_key_file(path).decrypt_json(env_blob, "env"), {"a": 1})
            with patch.dict(os.environ, {"LIFESPACE_MASTER_KEY": "invalid"}):
                with self.assertRaises(ValueError):
                    FieldCipher.from_key_file(path)
            with patch.dict(os.environ):
                os.environ.pop("LIFESPACE_MASTER_KEY", None)
                file_cipher = FieldCipher.from_key_file(path)
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
                self.assertEqual(len(path.read_bytes()), 32)
                blob = file_cipher.encrypt_json({"a": "复诊"}, "file")
                self.assertEqual(FieldCipher.from_key_file(path).decrypt_json(blob, "file"), {"a": "复诊"})

    def test_aes_gcm_real_envelope_and_tamper_detection(self):
        cipher = FieldCipher(KEY)
        data = {"patient": "STUDY-ABC", "scales": [4, 0, 9]}
        blob = cipher.encrypt_json(data, "patient:STUDY-ABC")
        self.assertEqual(blob[:4], b"LSS1")
        self.assertEqual(json.loads(AESGCM(KEY).decrypt(blob[4:16], blob[16:], b"patient:STUDY-ABC")), data)
        self.assertNotEqual(blob[4:16], cipher.encrypt_json(data, "patient:STUDY-ABC")[4:16])
        with self.assertRaises(InvalidTag):
            cipher.decrypt_json(blob, "patient:STUDY-DEF")
        with self.assertRaises(InvalidTag):
            cipher.decrypt_json(blob[:-1] + bytes([blob[-1] ^ 1]), "patient:STUDY-ABC")
        with self.assertRaises(ValueError):
            cipher.decrypt_json(b"LSS2" + blob[4:], "patient:STUDY-ABC")
        with self.assertRaises(ValueError):
            FieldCipher(b"short")

    def test_sessions_slide_expire_and_cannot_be_revived(self):
        sessions = SessionManager(idle_timeout_seconds=10)
        token = sessions.create_session(NURSE, now=100)
        self.assertEqual(sessions.validate_session(token, now=110), NURSE)
        self.assertEqual(sessions.validate_session(token, now=120), NURSE)
        with self.assertRaises(AuthError):
            sessions.validate_session(token, now=131)
        with self.assertRaises(AuthError):
            sessions.validate_session(token, now=121)

    def test_permissions_and_revoke(self):
        sessions = SessionManager()
        user = NURSE.copy()
        token = sessions.create_session(user, now=0)
        user["role"] = "admin"
        sessions.require_permission(token, "patient:write", now=1)["role"] = "admin"
        with self.assertRaises(PermissionDeniedError):
            sessions.require_permission(token, "model:recalibrate", now=2)
        self.assertEqual(ROLE_PERMISSIONS["admin"], ROLE_PERMISSIONS["nurse"] | ROLE_PERMISSIONS["researcher"] |
                         {"user:manage", "audit:read", "audit:verify", "model:load"})
        sessions.revoke_session(token)
        with self.assertRaises(AuthError):
            sessions.validate_session(token, now=3)


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "clinical.db"
        self.repo = ClinicalRepository(self.path, master_key=KEY)

    def save_visit(self, lsa, visit_date="2026-04-01", study_id="CASE-01", age=71, **extra):
        record = {"patient_id": study_id, "lsa_total": lsa, "age": age, "sex": "female",
                  "bi": 75, "tug": 18, "mmse": 25, "mfes": [7] * 14, "gds15": 4, "ssrs": 30, **extra}
        scored = score_patient_record(record)
        return self.repo.save_assessment(
            study_id, visit_date, "Scheduled visit", record, scored, build_webber_profile(scored),
            predict_individual_risk(FEATURES, BUNDLE), NURSE,
        )

    def test_readonly_audit_never_reports_a_stale_wal_snapshot(self):
        with closing(sqlite3.connect(self.path)) as writer:
            writer.execute("PRAGMA wal_autocheckpoint=0")
            writer.execute("PRAGMA user_version=1")
            writer.commit()
            self.assertGreater(Path(str(self.path) + "-wal").stat().st_size, 0)
            with self.assertRaisesRegex(sqlite3.OperationalError, "checkpoint"):
                ClinicalRepository.verify_audit_file(self.path)
        self.assertTrue(ClinicalRepository.verify_audit_file(self.path)["valid"])

    def test_demo_mode_persists_visit_flag_when_reopened_without_demo(self):
        self.save_visit(68)
        self.repo = ClinicalRepository(self.path, master_key=KEY, demo_mode=True)
        self.save_visit(52, "2026-06-01")
        reopened = ClinicalRepository(self.path, master_key=KEY)
        visits = reopened.get_patient_trajectory("CASE-01", RESEARCHER)["visits"]
        self.assertEqual([v["is_demo"] for v in visits], [0, 1])
        self.assertEqual(reopened.export_deidentified_cohort_df(RESEARCHER).lsa_total.tolist(), [68])

    def test_concurrent_initialization_shares_key_and_seeds_users_once(self):
        path = self.path.with_name("concurrent.db")
        workers = 8
        ready = Barrier(workers)

        def open_repository(_):
            ready.wait(timeout=5)
            return ClinicalRepository(path, demo_mode=True)

        with patch.dict(os.environ):
            os.environ.pop("LIFESPACE_MASTER_KEY", None)
            with ThreadPoolExecutor(max_workers=workers) as pool:
                repos = list(pool.map(open_repository, range(workers)))
        blob = repos[0].cipher.encrypt_json({"ready": True}, "test")
        for repo in repos:
            self.assertEqual(repo.cipher.decrypt_json(blob, "test"), {"ready": True})
        with repos[-1]._transaction() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0], 3)

    def test_schema_wal_foreign_keys_and_encrypted_values(self):
        marker = "fixture-only clinical observation"
        self.save_visit(66, notes=marker)
        with self.repo._transaction() as conn:
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            visit = conn.execute("SELECT encrypted_payload FROM visits").fetchone()[0]
            demographics = conn.execute("SELECT encrypted_demographics FROM patients").fetchone()[0]
            self.assertEqual(visit[:4], b"LSS1")
            self.assertEqual(demographics[:4], b"LSS1")
            self.assertNotIn(marker.encode(), visit)
            for table in ("patients", "visits", "users", "audit_log", "clinical_feedback"):
                columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
                self.assertFalse(columns & {"name", "phone", "email", "address", "mrn", "national_id"})
        self.assertNotIn(marker.encode(), self.path.read_bytes())
        reopened = ClinicalRepository(self.path, master_key=KEY)
        self.assertEqual(reopened.get_patient_trajectory("CASE-01", NURSE)["visits"][0]["record"]["notes"], marker)

    def test_demo_users_and_admin_creation_are_audited(self):
        ClinicalRepository(self.path, master_key=KEY, demo_mode=True)
        for role, password in DEMO_PASSWORDS.items():
            user = self.repo.authenticate(f"{role}_demo", password)
            self.assertEqual(user["role"], role)
            self.assertNotIn("password_hash", user)
        self.assertIsNone(self.repo.authenticate("person@example.test", "wrong"))
        self.assertIsNone(self.repo.authenticate("nurse_demo", "wrong"))
        with self.assertRaises(PermissionDeniedError):
            self.repo.create_user("RC-204", "LongPassword", "nurse", "Ward", NURSE)
        user = self.repo.create_user("RC-204", "LongPassword", "researcher", "Unit", ADMIN)
        self.assertEqual(user["username"], "RC-204")
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE users SET active=0 WHERE username='RC-204'")
        self.assertIsNone(self.repo.authenticate("RC-204", "LongPassword"))
        reopened = ClinicalRepository(self.path, master_key=KEY)
        with reopened._transaction() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0], 4)
        logs = reopened.list_audit_log()
        self.assertEqual(sum(row["action"] == "LOGIN_SUCCESS" for row in logs), 3)
        self.assertEqual(sum(row["action"] == "LOGIN_FAILED" for row in logs), 3)
        self.assertEqual(sum(row["action"] == "USER_CREATE" for row in logs), 1)
        self.assertNotIn("person@example.test", json.dumps(logs))
        self.assertTrue(reopened.verify_audit_chain()["valid"])

    def test_audit_hash_chain_verifies_exact_bytes_and_changed_details(self):
        self.repo.append_audit("tester", "admin", "CHECK", "cohort", "", details={"z": 2, "a": "复诊"})
        row = self.repo.list_audit_log()[0]
        fields = ("seq", "timestamp_utc", "actor_username", "actor_role", "action", "resource_type",
                  "resource_id", "status", "details_json", "prev_hash")
        self.assertEqual(row["prev_hash"], "0" * 64)
        self.assertEqual(row["entry_hash"], sha256("|".join(str(row[key]) for key in fields).encode()).hexdigest())
        self.assertTrue(self.repo.verify_audit_chain()["valid"])
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE audit_log SET details_json='{}' WHERE seq=1")
        result = self.repo.verify_audit_chain()
        self.assertEqual((result["valid"], result["broken_seq"], result["reason"]), (False, 1, "entry_hash_mismatch"))

    def test_audit_concurrent_writes_and_missing_middle_row(self):
        def write(i):
            self.repo.append_audit("tester", "admin", "CHECK", "cohort", str(i))
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(write, range(18)))
        self.assertEqual(self.repo.verify_audit_chain()["total_entries"], 18)
        self.assertTrue(self.repo.verify_audit_chain()["valid"])
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("DELETE FROM audit_log WHERE seq=9")
        result = self.repo.verify_audit_chain()
        self.assertEqual((result["valid"], result["broken_seq"], result["reason"]), (False, 9, "sequence_gap"))

    def test_audit_tail_deletion_and_link_tamper(self):
        for number in range(3):
            self.repo.append_audit("tester", "admin", "CHECK", "cohort", str(number))
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("DELETE FROM audit_log WHERE seq=3")
        self.assertEqual(self.repo.verify_audit_chain()["reason"], "missing_tail")
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE audit_log SET prev_hash='changed' WHERE seq=2")
        self.assertEqual(self.repo.verify_audit_chain()["reason"], "previous_hash_mismatch")

    def test_visit_timeline_recomputes_neighbors_when_backfilled(self):
        self.save_visit(66, "2026-02-01", age=70)
        latest = self.save_visit(46, "2026-04-01", age=72)
        self.assertEqual(latest["delta_lsa_prev"], -20)
        self.assertEqual(latest["alert_level"], "red")
        mid = self.save_visit(58, "2026-03-01", age=71)
        self.assertTrue(mid["longitudinal"]["mcid_decline"])
        self.save_visit(68, "2026-01-01", age=69)
        same_day = self.save_visit(50, "2026-03-01", age=71)
        self.assertEqual(same_day["delta_lsa_prev"], -8)
        trajectory = self.repo.get_patient_trajectory("CASE-01", NURSE)
        self.assertEqual([v["lsa_total"] for v in trajectory["visits"]], [68, 66, 58, 50, 46])
        self.assertEqual([v["delta_lsa_prev"] for v in trajectory["visits"]], [None, -2, -8, -8, -4])
        self.assertEqual((trajectory["enrollment_date"], trajectory["net_change"]), ("2026-01-01", -22))
        self.assertEqual(trajectory["overall_alert_level"], "amber")
        self.assertEqual(trajectory["demographics"]["age"], 72)
        self.assertEqual(self.repo.list_patients(NURSE)[0]["latest_lsa"], 46)

    def test_rejected_assessment_or_feedback_leaves_no_records(self):
        with self.assertRaises(PIIDetectedError):
            self.save_visit(75, notes={"Phone": "hidden"})
        with self.assertRaises(PIIDetectedError):
            self.repo.submit_feedback("ui", 5, "workbench", "Contact test@example.test", NURSE)
        for rating in (0, 6, True, 2.5):
            with self.assertRaises(ValueError):
                self.repo.submit_feedback("ui", rating, "workbench", "Fine", NURSE)
        with self.repo._transaction() as conn:
            for table in ("patients", "visits", "clinical_feedback", "audit_log"):
                self.assertEqual(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)
        submitted = self.repo.submit_feedback("ui", 4, "workbench", "Clear controls", NURSE)
        self.assertEqual(submitted["status"], "open")
        self.assertEqual(self.repo.list_feedback(RESEARCHER, 1), [submitted])

    def test_invalid_audit_actor_rolls_back_assessment_atomically(self):
        record = {"lsa_total": 68}
        scored = score_patient_record(record)
        with self.assertRaises(PIIDetectedError):
            self.repo.save_assessment(
                "CASE-01", "2026-01-01", "Follow-up", record, scored, build_webber_profile(scored),
                predict_individual_risk(FEATURES, BUNDLE), {"username": "a@example.test", "role": "nurse"},
            )
        with self.repo._transaction() as conn:
            self.assertIsNone(conn.execute("SELECT 1 FROM patients").fetchone())
            self.assertIsNone(conn.execute("SELECT 1 FROM visits").fetchone())

    def test_export_education_is_a_closed_categorical_field(self):
        record = {"lsa_total": 67, "education": "=unrecognized_text"}
        scored = score_patient_record(record)
        self.repo.save_assessment(
            "CASE-01", "2026-01-01", "Visit", record, scored, build_webber_profile(scored),
            predict_individual_risk(FEATURES, BUNDLE), NURSE,
        )
        export = self.repo.export_deidentified_cohort_df(RESEARCHER)
        self.assertIsNone(export.loc[0, "education"])
        self.assertNotIn("unrecognized_text", export.to_csv(index=False))

    def test_ciphertext_swap_across_patients_fails(self):
        first = self.save_visit(58)
        second = self.save_visit(63, study_id="CASE-02")
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE visits SET encrypted_payload=(SELECT encrypted_payload FROM visits WHERE visit_id=?) "
                         "WHERE visit_id=?", (first["visit_id"], second["visit_id"]))
        with self.assertRaises(InvalidTag):
            self.repo.get_patient_trajectory("CASE-02", NURSE)

    def test_ciphertext_swap_same_patient_same_date_fails_for_trajectory_and_export(self):
        self.save_visit(58)
        self.save_visit(63)
        self.assertEqual(self.repo.get_patient_trajectory("CASE-01", NURSE)["n_visits"], 2)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            rows = conn.execute("SELECT visit_id, encrypted_payload FROM visits ORDER BY visit_id").fetchall()
            conn.executemany("UPDATE visits SET encrypted_payload = ? WHERE visit_id = ?",
                             [(rows[0][1], rows[1][0]), (rows[1][1], rows[0][0])])
        with self.assertRaises(InvalidTag):
            self.repo.get_patient_trajectory("CASE-01", NURSE)
        with self.assertRaises(InvalidTag):
            self.repo.export_deidentified_cohort_df(RESEARCHER)

    def test_legacy_visit_migration_preserves_data_and_synthetic_provenance(self):
        self.save_visit(58, synthetic_demo=True)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            visit_id, blob = conn.execute("SELECT visit_id, encrypted_payload FROM visits").fetchone()
            payload = self.repo.cipher.decrypt_json(blob, f"visit:CASE-01:{visit_id}:2026-04-01")
            legacy = self.repo.cipher.encrypt_json(payload, "visit:CASE-01:2026-04-01")
            conn.execute("UPDATE visits SET encrypted_payload = ?", (legacy,))
            conn.execute("PRAGMA user_version = 0")
        migrated = ClinicalRepository(self.path, master_key=KEY)
        exported = migrated.export_deidentified_cohort_df(RESEARCHER, include_synthetic=True)
        self.assertEqual(exported[["lsa_total", "synthetic_demo"]].iloc[0].tolist(), [58, 1])
        self.assertTrue(migrated.export_deidentified_cohort_df(RESEARCHER).empty)
        with migrated._transaction() as conn:
            current_blob = conn.execute("SELECT encrypted_payload FROM visits").fetchone()[0]
        with self.assertRaises(InvalidTag):
            migrated.cipher.decrypt_json(current_blob, "visit:CASE-01:2026-04-01")
        self.assertEqual(migrated.cipher.decrypt_json(current_blob, f"visit:CASE-01:{visit_id}:2026-04-01"), payload)

    def test_non_demo_repository_has_no_seed_and_first_admin_is_atomic(self):
        with self.repo._transaction() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0], 0)

        def bootstrap(username):
            try:
                return self.repo.bootstrap_admin(username, "Fixture only!", "Ward")
            except ValueError as exc:
                return str(exc)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(bootstrap, ("FIRST-A", "FIRST-B")))
        users = [result for result in results if isinstance(result, dict)]
        self.assertEqual(len(users), 1)
        self.assertIn("Users already exist.", results)
        self.assertEqual(self.repo.authenticate(users[0]["username"], "Fixture only!")["role"], "admin")
        self.assertIsNone(self.repo.authenticate("admin_demo", DEMO_PASSWORDS["admin"]))

    def test_export_filters_before_latest_selection_and_marks_every_row(self):
        self.save_visit(58)
        self.save_visit(69, "2026-05-01", synthetic_demo=True)
        self.save_visit(77, "2026-06-01", study_id="CASE-02", synthetic_demo=True)
        clean = self.repo.export_deidentified_cohort_df(RESEARCHER)
        self.assertEqual(clean[["lsa_total", "synthetic_demo"]].values.tolist(), [[58, 0]])
        included = self.repo.export_deidentified_cohort_df(RESEARCHER, latest_only=False, include_synthetic=True)
        self.assertEqual(included[["lsa_total", "synthetic_demo"]].values.tolist(), [[58, 0], [69, 1], [77, 1]])
        self.assertEqual(included.patient_id.nunique(), 2)

    def test_demo_seed_and_export_are_idempotent_and_allowlisted(self):
        self.repo.seed_demo_longitudinal_patients(ADMIN, model_bundle=BUNDLE)
        self.repo.seed_demo_longitudinal_patients(ADMIN, model_bundle=BUNDLE)
        for i, scores in enumerate(([66, 58, 46], [38, 50, 64], [78, 82]), start=1):
            item = self.repo.get_patient_trajectory(f"IMMU-2026-{i:03d}", NURSE)
            self.assertEqual([v["lsa_total"] for v in item["visits"]], scores)
        latest = self.repo.export_deidentified_cohort_df(RESEARCHER, include_synthetic=True)
        all_visits = self.repo.export_deidentified_cohort_df(RESEARCHER, latest_only=False, include_synthetic=True)
        self.assertEqual((len(latest), len(all_visits)), (3, 8))
        self.assertEqual(set(latest["lsa_total"]), {46, 64, 82})
        self.assertNotIn("IMMU-", all_visits.to_csv(index=False))
        self.assertFalse(set(all_visits.columns) & {"visit_date", "enrollment_date", "recorded_by", "comment_text"})
        self.assertEqual(score_cohort_dataframe(latest)["qc"]["n_rows"], 3)
        self.assertEqual(self.repo.list_audit_log()[0]["action"], "COHORT_EXPORT")


class ClinicalScoringRegressionTests(unittest.TestCase):
    def test_lsa_total_bounds(self):
        for value in (121, -1, True, np.nan, np.inf, -np.inf):
            with self.subTest(value=value), self.assertRaises(ValueError):
                score_patient_record({"lsa_total": value})

    def test_lsa_item_domains(self):
        levels = [dict(level=k, reached=True, frequency=1, independence=2) for k in range(1, 6)]
        for field, invalid in (("level", (True, 1.9)), ("reached", (2, -1, 1.5)),
                               ("frequency", (True, 1.9, 5, 0)), ("independence", (True, 1.2, 3))):
            for value in invalid:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    score_lsa([{**levels[0], field: value}, *levels[1:]])
        for value in (False, 0, 0.0):
            result = score_lsa([{**levels[0], "reached": value}, *levels[1:]])
            self.assertEqual(result["levels"][0], dict(level=1, reached=False, frequency=0, independence=0.0))

    def test_lsa_batch_counts_invalid_fields_and_preserves_other_rows(self):
        row = {f"ls{k}_{field}": value for k in range(1, 6)
               for field, value in (("reached", 1), ("freq", 4), ("ind", 2))}
        changes = [{}, {"ls1_reached": 2}, {"ls1_freq": 1.9}, {"ls1_freq": 5, "ls1_ind": 1.2},
                   {"ls1_ind": 999}, {"ls1_reached": 0, "ls1_freq": 999}]
        result = score_cohort_dataframe(pd.DataFrame([{**row, **change} for change in changes]))
        self.assertEqual(result["qc"]["lsa_item_invalid_counts"], {"ls1_reached": 1, "ls1_freq": 2, "ls1_ind": 1})
        self.assertEqual(result["qc"]["invalid_lsa_item_rows"], 3)
        self.assertTrue(result["data"].loc[1:4, ["lsa_total", "lsa_m", "lsa_i", "lsa_e"]].isna().all().all())
        self.assertEqual(result["data"].lsa_total.iloc[[0, 5]].tolist(), [120, 112])

    def test_ssrs_requires_valid_source_counts(self):
        items = {f"item{k}": 1 for k in range(1, 11)}
        items.update(item5=5, item6=[], item7=0)
        self.assertEqual(score_ssrs(items)["ssrs_total"], 12)
        for field in ("item6", "item7"):
            with self.assertRaises(ValueError):
                score_ssrs({k: v for k, v in items.items() if k != field})
            for value in (None, True, 1.5, -1, 10, np.inf, np.nan, [None], [" "], ["x"] * 10):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    score_ssrs({**items, field: value})
        for field, value in (("item5", 4), ("item1", True), ("item9", np.inf)):
            with self.assertRaises(ValueError):
                score_ssrs({**items, field: value})

    def test_partial_assessment_retains_independent_foci(self):
        for record, domain in (({"gds15": 15}, "Depressive Symptoms"), ({"tug": 18}, "Physical & Fall Safety"),
                               ({"fall_history_1yr": True}, "Physical & Fall Safety")):
            profile = build_webber_profile(score_patient_record(record))
            foci = generate_nursing_foci(profile, "en")
            self.assertEqual([f["priority"] for f in foci], ["Assessment", "High"])
            self.assertEqual(foci[1]["domain"], domain)
            self.assertEqual(generate_nursing_foci(profile, " ZH "), generate_nursing_foci(profile, "zh"))
            html = render_clinical_report_html(profile, lang='en" onclick="alert(1)')
            self.assertIn('<html lang="en">', html)

    def test_empty_profile_and_scored_empty_record_have_no_observed_domains(self):
        for source in ({}, score_patient_record({})):
            p = build_webber_profile(source)
            self.assertEqual(p["profile_type"], "webber_inspired_heuristic_unvalidated")
            self.assertEqual(p["observed_domain_count"], 0)
            self.assertEqual(set(p["domain_burdens"].values()), {None})
            self.assertEqual(set(p["insufficient_domains"]), set(p["domain_burdens"]))
            self.assertIsNone(p["overall_barrier_index"])
            self.assertIsNone(p["dominant_barrier"])
            for lang, label in (("en", "Insufficient assessment data"), ("zh", "资料不足，暂无法生成护理建议")):
                foci = generate_nursing_foci(p, lang)
                self.assertEqual([focus["domain"] for focus in foci], [label])
                self.assertIn("LSA-C", foci[0]["action"])
                self.assertNotIn("Routine", str(foci))

    def test_partial_profile_averages_only_observed_domains(self):
        one = build_webber_profile({"bi_total": 100, "mmse_score": float("nan")})
        self.assertEqual(one["domain_burdens"]["physical"], 0)
        self.assertEqual(one["observed_domain_count"], 1)
        self.assertIsNone(one["overall_barrier_index"])
        two = build_webber_profile({"bi_total": 100, "ssrs_total": 35})
        self.assertEqual(two["observed_domain_count"], 2)
        self.assertEqual(two["overall_barrier_index"], 25.0)

    def test_low_risk_partial_record_does_not_recommend_routine_outdoor_activity(self):
        profile = build_webber_profile(score_patient_record({"lsa_total": 100, "bi": 99, "housing": "elevator"}))
        foci = generate_nursing_foci(profile, "en")
        self.assertIn("Insufficient assessment data", [focus["domain"] for focus in foci])
        self.assertNotIn("Routine Maintenance", [focus["domain"] for focus in foci])

    def test_unobserved_plot_displays_na_with_unvalidated_label(self):
        with TemporaryDirectory() as directory:
            target = Path(directory) / "empty.svg"
            plot_patient_conical_profile(build_webber_profile({}), target)
            svg = target.read_text()
            self.assertIn("B. Webber-Inspired Barrier Profile (Heuristic, Unvalidated)", svg)
            self.assertGreaterEqual(svg.count("<!-- N/A -->"), 5)
            self.assertIn("Overall Barrier Index = N/A", svg)

    def test_scale_bounds_mask_derived_flags_and_preserve_valid_endpoints(self):
        frame = pd.read_csv(StringIO(
            "lsa_total,bi,tug,mmse,gds15,mfes,ssrs,education\n"
            "121,150,-1,31,16,11,67,primary\n"
            "120,100,300,30,15,10,66,primary\n"
            "0,0,0,0,0,0,12,primary\n"
            "-99,888,0.01,-1,-1,-1,11,primary\n"
            "unknown,-1,301,999,unknown,inf,unknown,primary\n"
        ))
        result = score_cohort_dataframe(frame)
        values = result["data"].drop(columns="education")
        self.assertTrue(values.iloc[0].isna().all())
        self.assertTrue(values.iloc[1].notna().all())
        self.assertTrue(pd.isna(values.loc[2, "tug_impaired"]))
        self.assertEqual(values.loc[3, "tug_impaired"], 0)
        self.assertEqual(result["qc"]["out_of_range_counts"],
                         {"lsa_total": 1, "bi": 2, "tug": 3, "mmse": 2, "gds15": 2, "mfes": 3, "ssrs": 2})
        self.assertEqual(result["qc"]["lsa_restricted_count"], 1)


class AnalyticsTests(unittest.TestCase):
    def test_intercept_update_matches_observed_prevalence_without_changing_slope(self):
        bundle = {"model_name": "BI model", "selected_features": ["bi"], "intercept_raw": 2.0,
                  "coefficients_raw": {"bi": -0.025}, "train_medians": {"bi": 75.0}}
        df = shifted_cohort()
        result = recalibrate_model_bundle(bundle, df, method="intercept_only")
        self.assertEqual(result["recalibration_params"]["beta_slope"], 1.0)
        self.assertEqual(bundle["coefficients_raw"], result["updated_bundle"]["coefficients_raw"])
        self.assertAlmostEqual(result["after_metrics"]["mean_predicted_risk"], df.lsa_restricted.mean(), places=6)
        self.assertEqual(result["before_metrics"]["auc"], result["after_metrics"]["auc"])
        self.assertLess(result["after_metrics"]["brier"], result["before_metrics"]["brier"])

    def test_logistic_recalibration_folds_parameters_into_portable_equation(self):
        df = shifted_cohort()
        old = deepcopy(BUNDLE)
        result = recalibrate_model_bundle(BUNDLE, df)
        updated = result["updated_bundle"]
        params = result["recalibration_params"]
        a, b = params["alpha_intercept"], params["beta_slope"]
        self.assertEqual(BUNDLE, old)
        self.assertGreater(b, 0)
        self.assertEqual(updated["intercept_raw"], round(a + b * old["intercept_raw"], 6))
        self.assertEqual(updated["coefficients_raw"], {f: round(b * c, 6) for f, c in old["coefficients_raw"].items()})
        X = df.reindex(columns=old["selected_features"]).fillna(old["train_medians"])
        lp = old["intercept_raw"] + X.to_numpy() @ np.array(list(old["coefficients_raw"].values()))
        self.assertAlmostEqual(result["before_metrics"]["mean_predicted_risk"], expit(lp).mean(), places=12)
        self.assertAlmostEqual(result["after_metrics"]["calibration_intercept"], 0, places=4)
        self.assertAlmostEqual(result["after_metrics"]["calibration_slope"], 1, places=4)
        self.assertEqual(updated["recalibration_metadata"]["n_external"], len(df))
        self.assertEqual(updated["recalibration_metadata"]["events_external"], int(df.lsa_restricted.sum()))
        for metrics in (result["before_metrics"], result["after_metrics"]):
            self.assertEqual(set(metrics), {
                "auc", "brier", "calibration_intercept", "calibration_slope", "hosmer_lemeshow_chi2",
                "hosmer_lemeshow_p", "mean_predicted_risk", "observed_prevalence",
                "evaluation_scope", "n_samples", "n_events", "citl", "eo_ratio",
            })
        json.dumps(result, allow_nan=False)

    def test_recalibration_rejects_reversed_or_single_class_outcomes(self):
        inverted = shifted_cohort()
        inverted["lsa_restricted"] = 1 - inverted["lsa_restricted"]
        with self.assertRaisesRegex(ValueError, "positive"):
            recalibrate_model_bundle(BUNDLE, inverted)
        with self.assertRaisesRegex(ValueError, "binary"):
            recalibrate_model_bundle(BUNDLE, inverted.assign(lsa_restricted=1))

    def test_nested_cv_oof_and_paired_metrics_match_independent_calculation(self):
        df = generate_demo_cohort(145, seed=2034)
        df.loc[df.index[:15], "bi"] = np.nan
        imputer_sizes, scaler_sizes = set(), set()
        original_imputer_fit, original_scaler_fit = SimpleImputer.fit, StandardScaler.fit

        def observe_imputer_fit(estimator, X, y=None):
            imputer_sizes.add(len(X))
            return original_imputer_fit(estimator, X, y)

        def observe_scaler_fit(estimator, X, y=None, sample_weight=None):
            scaler_sizes.add(len(X))
            return original_scaler_fit(estimator, X, y, sample_weight=sample_weight)

        with patch.object(SimpleImputer, "fit", observe_imputer_fit), patch.object(
            StandardScaler, "fit", observe_scaler_fit,
        ):
            result = benchmark_prediction_models(df, outer_splits=3, inner_splits=2, n_bootstrap=20)
        self.assertEqual(imputer_sizes, {48, 49, 96, 97})
        self.assertEqual(scaler_sizes, imputer_sizes)
        y = df.lsa_restricted.to_numpy()
        models = {m["model"]: m for m in result["models"]}
        self.assertEqual(set(models), {"baseline_logistic", "penalized_logistic", "random_forest", "gradient_boosting"})
        self.assertEqual((result["n_samples"], result["n_events"]), (145, int(y.sum())))
        self.assertEqual(models["penalized_logistic"]["display_name"], "Penalized Logistic (L1/L2)")
        self.assertEqual(result["bootstrap_scope"], "fixed_oof_predictions")
        self.assertIn("optimistic", result["selection_bias_note"])
        base = np.array(models["baseline_logistic"]["oof_prob"])
        for name, row in models.items():
            p = np.array(row["oof_prob"])
            self.assertEqual(p.size, len(df))
            self.assertTrue(((0 <= p) & (p <= 1)).all())
            self.assertAlmostEqual(row["oof_auc"], roc_auc_score(y, p))
            self.assertAlmostEqual(row["brier"], float(np.mean((p - y) ** 2)))
            self.assertEqual(len(row["oof_auc_95ci"]), 2)
            decision = p >= 0.4
            self.assertAlmostEqual(row["net_benefit_at_40pct"],
                                   (sum(decision[y == 1]) - 2 / 3 * sum(decision[y == 0])) / len(y))
            if name == "baseline_logistic":
                continue
            delta = p - base
            event, nonevent = delta[y == 1], delta[y == 0]
            n1 = (sum(event > 0) - sum(event < 0)) / len(event)
            n0 = (sum(nonevent < 0) - sum(nonevent > 0)) / len(nonevent)
            self.assertAlmostEqual(row["delta_auc"], roc_auc_score(y, p) - roc_auc_score(y, base))
            self.assertEqual(len(row["delta_auc_95ci"]), 2)
            self.assertTrue(0 < row["delta_auc_p"] <= 1)
            self.assertAlmostEqual(row["nri_events"], n1)
            self.assertAlmostEqual(row["nri_nonevents"], n0)
            self.assertAlmostEqual(row["continuous_nri"], n1 + n0)
            self.assertAlmostEqual(row["idi"], event.mean() - nonevent.mean())
        self.assertEqual(result["recommended_model"], max(models, key=lambda m: models[m]["oof_auc"]))
        json.dumps(result, allow_nan=False)

    def test_benchmark_rejects_insufficient_folds_repeat_patients_and_outcome_leakage(self):
        df = generate_demo_cohort(60, seed=2040)
        with self.assertRaisesRegex(ValueError, "Insufficient"):
            benchmark_prediction_models(df, outer_splits=60)
        with self.assertRaisesRegex(ValueError, "one row per patient"):
            benchmark_prediction_models(pd.concat([df, df.iloc[:1]]))
        with self.assertRaisesRegex(ValueError, "independently"):
            benchmark_prediction_models(df, predictors=("age", "lsa_total"))

    def test_direct_outcome_leakage_is_rejected_before_screening(self):
        df = generate_demo_cohort(100).rename(columns={"lsa_restricted": "target"})
        for feature in ("target", "lsa_total", "lsa_restricted", "lsa_restricted_lt60", "lsa_boundary_60"):
            with self.subTest(feature=feature), self.assertRaisesRegex(ValueError, "independently"):
                fit_and_validate_model(df, "target", ["bi", "tug", feature])

    def test_inner_preprocessing_fits_only_inner_training_rows(self):
        df = generate_demo_cohort(100)
        df["marker"] = np.arange(len(df), dtype=float)
        df.loc[::4, "bi"] = np.nan
        imputed, scaled = [], []
        fit_imputer, fit_scaler = SimpleImputer.fit, StandardScaler.fit

        def impute(obj, X, y=None):
            imputed.append(X.copy())
            return fit_imputer(obj, X, y)

        def scale(obj, X, y=None, **kwargs):
            scaled.append(np.asarray(X).copy())
            return fit_scaler(obj, X, y, **kwargs)

        with patch.object(SimpleImputer, "fit", impute), patch.object(StandardScaler, "fit", scale):
            fit_and_validate_model(df, "lsa_restricted", ["marker", "bi", "tug"], n_bootstrap=1)
        self.assertEqual([len(x) for x in imputed], [56]*5 + [70])
        self.assertEqual([len(x) for x in scaled], [56]*5 + [70, 70])
        for raw, x in zip(imputed, scaled):
            np.testing.assert_allclose(x, raw.fillna(raw.median()).to_numpy())
            self.assertTrue(set(raw.index) <= set(range(70)))
        np.testing.assert_array_equal(np.bincount(np.concatenate([x.index for x in imputed[:-1]])), [4]*70)

    def test_temporal_fallback_reports_actual_mode_and_patient_verification(self):
        df = generate_demo_cohort(120)
        for frame in (df.drop(columns="enrollment_date"), df.assign(enrollment_date="bad"),
                      df.assign(enrollment_date="2026-01-01"), df.rename(columns={"patient_id": "study_id"})):
            b = fit_and_validate_model(frame, "lsa_restricted", DEFAULT_PREDICTORS, n_bootstrap=1)["model_bundle"]
            self.assertEqual(b["split_mode"], "temporal" if "study_id" in frame else "stratified_fallback")
            self.assertEqual(b["leakage_guard"]["patient_level_split_verified"], "patient_id" in frame)

    def test_repeated_random_split_balances_events_and_is_deterministic(self):
        patients = generate_demo_cohort(100)
        patients["lsa_restricted"] = (patients.index < 20).astype(int)
        visits = pd.concat([patients, patients, patients], ignore_index=True)
        def fit():
            return fit_and_validate_model(visits, "lsa_restricted", DEFAULT_PREDICTORS,
                                          split_mode="random", n_bootstrap=3, random_state=71)
        first, second = fit(), fit()
        self.assertEqual(first["model_bundle"], second["model_bundle"])
        np.testing.assert_array_equal(first["p_test"], second["p_test"])
        self.assertEqual((len(first["y_test"]), sum(first["y_test"])), (90, 18))

    def test_recalibration_rejects_canonical_row_overlap_without_identifiers(self):
        df = generate_demo_cohort(100)
        reversed_rows = df.drop(columns="patient_id").iloc[::-1, ::-1].reset_index(drop=True)
        reversed_rows["bi"] = reversed_rows.bi.astype(float)
        unrelated = reversed_rows.assign(bi=reversed_rows.bi + 0.25)
        for heldout in (reversed_rows, pd.concat([unrelated, reversed_rows.iloc[:1]]),
                        unrelated.assign(patient_id=df.patient_id)):
            with self.assertRaisesRegex(ValueError, "^validation_df overlaps with external_df; "
                                        "provide strictly disjoint held-out records$"):
                recalibrate_model_bundle(BUNDLE, df, method="intercept_only", validation_df=heldout)

    def test_scenario_selection_is_independent_of_zero_delta(self):
        bundle = deepcopy(BUNDLE)
        bundle["selected_features"].remove("ssrs")
        results = evaluate_input_scenarios(dict(FEATURES, bi=100), bundle)
        by_name = {s["scenario"]: s for s in results["ranked_modifiable_levers"]}
        for name, selected in (("bi_plus_10", True), ("ssrs_plus_10", False)):
            self.assertEqual(by_name[name]["delta_modeled_risk"], 0)
            self.assertIs(by_name[name]["selected_in_model"], selected)
            self.assertEqual(by_name[name]["display_note"], "" if selected else "(not selected)")

    def test_epv_note_matches_returned_counts(self):
        result = estimate_sample_size()
        self.assertEqual(result["min_sample_protocol_formula"], 376)
        self.assertEqual(result["min_sample_minority_event_conservative"], 701)
        for token in ("376", "701", "EPV=10", "Riley", "2020"):
            self.assertIn(token, result["note"])
        self.assertIn("200", estimate_sample_size(10, .5, attrition_rate=0)["note"])

    def test_partial_identifiers_raise_in_both_modeling_paths(self):
        df = generate_demo_cohort(100)
        for missing in (np.nan, "  "):
            df.loc[0, "patient_id"] = missing
            for function in (fit_and_validate_model, benchmark_prediction_models):
                with self.subTest(function=function.__name__), self.assertRaisesRegex(ValueError, "Incomplete patient identifiers"):
                    function(df, outcome_col="lsa_restricted", predictors=DEFAULT_PREDICTORS)

    def test_test_auc_bootstrap_unit_tracks_patient_identifiers(self):
        df = generate_demo_cohort(100)
        for frame, unit in ((df, "patient_group"), (df.drop(columns="patient_id"), "row"), (df.assign(patient_id=""), "row")):
            bundle = fit_and_validate_model(frame, "lsa_restricted", DEFAULT_PREDICTORS, n_bootstrap=3)["model_bundle"]
            self.assertEqual(bundle["validation_metrics"]["bootstrap_unit"], unit)
            self.assertNotIn("bootstrap_optimism_corrected_auc", bundle["validation_metrics"])
            self.assertEqual(bundle["leakage_guard"]["patient_level_split_verified"], unit == "patient_group")

    def observe_patient_split(self, frame, mode):
        seen = []
        transform = SimpleImputer.transform

        def observe(estimator, X):
            seen.append(X.index.to_numpy())
            return transform(estimator, X)

        with patch.object(SimpleImputer, "transform", observe):
            bundle = fit_and_validate_model(frame, "lsa_restricted", DEFAULT_PREDICTORS, split_mode=mode,
                                            n_bootstrap=10)["model_bundle"]
        self.assertTrue(bundle["leakage_guard"]["patient_level_split_verified"])
        self.assertGreaterEqual(len(seen), 6)
        self.assertEqual(len(seen) % 2, 0)
        outer_train, outer_test = seen[-2:]
        for tr, va in zip(seen[:-2:2], seen[1:-2:2]):
            self.assertEqual(set(tr) | set(va), set(outer_train))
            self.assertFalse(set(frame.iloc[tr].patient_id) & set(frame.iloc[va].patient_id))
        return frame.iloc[outer_train], frame.iloc[outer_test]

    def test_temporal_split_groups_by_earliest_enrollment_even_if_first_visit_outcome_is_missing(self):
        baseline = generate_demo_cohort(100, seed=2026)
        baseline["enrollment_date"] = pd.date_range("2025-01-01", periods=len(baseline))
        followup = baseline.assign(enrollment_date=baseline.enrollment_date + pd.Timedelta(days=380))
        baseline.loc[0, "lsa_restricted"] = np.nan
        frame = pd.concat([baseline, followup], ignore_index=True)
        train, test = self.observe_patient_split(frame, "temporal")
        self.assertEqual(set(train.patient_id), set(baseline.patient_id.iloc[:70]))
        self.assertEqual(set(test.patient_id), set(baseline.patient_id.iloc[70:]))
        self.assertFalse(set(train.patient_id) & set(test.patient_id))

    def test_random_split_groups_on_both_available_identifiers(self):
        baseline = generate_demo_cohort(100, seed=2026).rename(columns={"patient_id": "study_id"})
        baseline["patient_id"] = ["P-" + value for value in baseline.study_id]
        followup = baseline.assign(study_id="F-" + baseline.study_id)
        other = baseline.assign(patient_id="X-" + baseline.patient_id)
        train, test = self.observe_patient_split(pd.concat([baseline, followup, other], ignore_index=True), "random")
        self.assertFalse(set(train.patient_id) & set(test.patient_id))
        self.assertFalse(set(train.study_id) & set(test.study_id))
        self.assertEqual((len(train), len(test)), (210, 90))

    def test_heldout_calibration_matches_independent_probabilities_without_refitting_update(self):
        # All-null model rows with the same outcome are indistinguishable across cohorts.
        df = shifted_cohort().dropna()
        update, heldout = df.iloc[:700], df.iloc[700:]
        for method in ("logistic_recalibration", "intercept_only"):
            with self.subTest(method=method):
                result = recalibrate_model_bundle(BUNDLE, update, method=method, validation_df=heldout)
                apparent_only = recalibrate_model_bundle(BUNDLE, update, method=method)
                self.assertEqual(result["recalibration_params"], apparent_only["recalibration_params"])
                self.assertEqual(result["before_metrics"], apparent_only["before_metrics"])
                self.assertEqual(result["after_metrics"], apparent_only["after_metrics"])
                self.assertEqual(result["before_metrics"]["evaluation_scope"], "apparent_in_sample_on_update_set")
                for key, bundle in (("heldout_before_metrics", BUNDLE), ("heldout_after_metrics", result["updated_bundle"])):
                    metrics = result[key]
                    X = heldout.reindex(columns=bundle["selected_features"]).fillna(bundle["train_medians"])
                    p = expit(bundle["intercept_raw"] + X @ pd.Series(bundle["coefficients_raw"]))
                    self.assertEqual(metrics["evaluation_scope"], "heldout_evaluation_set")
                    self.assertEqual(metrics["n_samples"], len(heldout))
                    self.assertAlmostEqual(metrics["brier"], ((p - heldout.lsa_restricted) ** 2).mean())
                    self.assertAlmostEqual(metrics["auc"], roc_auc_score(heldout.lsa_restricted, p))
                    self.assertAlmostEqual(metrics["eo_ratio"], p.sum() / heldout.lsa_restricted.sum())
                    logits = np.log(p / (1 - p))
                    self.assertAlmostEqual(expit(logits + metrics["citl"]).mean(), heldout.lsa_restricted.mean())
                self.assertEqual(result["apparent_after_metrics"], result["after_metrics"])

    def test_heldout_evaluation_rejects_overlapping_patient_ids(self):
        cohort = shifted_cohort().assign(study_id=lambda frame: [f"P-{i}" for i in frame.index])
        with self.assertRaisesRegex(ValueError, "validation_df overlaps with external_df"):
            recalibrate_model_bundle(BUNDLE, cohort.iloc[:701], validation_df=cohort.iloc[700:])
        with self.assertRaisesRegex(ValueError, "validation_df overlaps with external_df"):
            recalibrate_model_bundle(BUNDLE, cohort[["bi", "lsa_restricted"]],
                                     validation_df=cohort[["bi", "lsa_restricted"]].copy())

    def test_scenarios_separate_single_inputs_and_use_consistent_signed_deltas(self):
        self.assertIs(evaluate_input_scenarios, simulate_rehab_interventions)
        result = evaluate_input_scenarios(FEATURES, BUNDLE, {"tug": 29})
        expected = {
            "tug_minus_3s": ("tug", 14.0), "bi_plus_10": ("bi", 85.0), "mfes_plus_2": ("mfes", 9.0),
            "gds15_to_3": ("gds15", 3.0), "ssrs_plus_10": ("ssrs", 39.0),
        }
        for scenario in result["scenarios"][:-1]:
            feature, target = expected[scenario["scenario"]]
            self.assertEqual(scenario["applied_changes"], {feature: {"from": FEATURES[feature], "to": target}})
        combined = result["scenarios"][-1]
        self.assertEqual(combined["scenario_components"], list(expected))
        self.assertEqual(set(combined["applied_changes"]), {feature for feature, _ in expected.values()})
        self.assertNotIn("nnt_equiv", json.dumps(result))
        def raw_probability(values):
            lp = BUNDLE["intercept_raw"] + sum(
                beta * values[f] for f, beta in BUNDLE["coefficients_raw"].items()
            )
            return expit(lp)

        for scenario in [*result["scenarios"], result["custom_scenario"]]:
            values = {**FEATURES, **{f: v["to"] for f, v in scenario["applied_changes"].items()}}
            delta = raw_probability(values) - raw_probability(FEATURES)
            self.assertEqual(scenario["simulated_probability"], round(raw_probability(values), 4))
            self.assertEqual(scenario["baseline_probability"], round(raw_probability(FEATURES), 4))
            self.assertEqual(scenario["delta_modeled_risk"], round(delta, 6))
            self.assertEqual(scenario["delta_modeled_risk_pp"], round(delta * 100, 2))
            self.assertEqual(scenario["delta_modeled_risk_pp"], -scenario["risk_reduction_pp"])
        self.assertGreater(result["custom_scenario"]["delta_modeled_risk"], 0)
        self.assertIn("does not estimate causal treatment effects", result["interpretation"])

    def test_scenarios_rank_changes_without_mutating_inputs(self):
        base = FEATURES.copy()
        modifications = {"bi": 101, "tug": -2, "age": 40, "sex_male": 1, "unknown": 7,
                         "mmse": 41, "gds15": -1, "mfes": 15, "ssrs": 89,
                         "assistive_device": -1, "housing_stairs": 2}
        result = simulate_rehab_interventions(base, BUNDLE, modifications)
        self.assertEqual(FEATURES, base)
        self.assertEqual(result["locked_ignored"], ["age", "sex_male", "unknown"])
        self.assertEqual(len(result["scenarios"]), 6)
        self.assertEqual(len(result["ranked_modifiable_levers"]), 5)
        arrs = [scenario["arr"] for scenario in result["ranked_modifiable_levers"]]
        self.assertEqual(arrs, sorted(arrs, reverse=True))
        custom = result["custom_scenario"]
        self.assertEqual({f: d["to"] for f, d in custom["applied_changes"].items()},
                         {"bi": 100, "tug": 6, "mmse": 30, "gds15": 0, "mfes": 10, "ssrs": 66,
                          "assistive_device": 0, "housing_stairs": 1})
        self.assertAlmostEqual(custom["arr_pct_points"], 100 * custom["arr"])
        lp = BUNDLE["intercept_raw"] + sum(beta * base[f] for f, beta in BUNDLE["coefficients_raw"].items())
        self.assertAlmostEqual(custom["rrr_pct"], 100 * custom["arr"] / expit(lp))
        self.assertNotIn("nnt_equiv", custom)
        self.assertEqual(result["scenarios"][-1]["scenario"], "combined_tug_bi_mfes_gds_ssrs")
        self.assertGreater(result["scenarios"][-1]["arr"], max(arrs))

    def test_scenarios_normalize_zero_after_rounded_probability_subtraction(self):
        model = {
            "intercept_raw": 0.0,
            "selected_features": ["bi"],
            "coefficients_raw": {"bi": 0.000001},
            "train_medians": {"bi": 75.0},
        }
        result = evaluate_input_scenarios(FEATURES, model, {"bi": 85})
        keys = ("arr", "arr_pct_points", "rrr_pct", "delta_modeled_risk",
                "delta_modeled_risk_pp", "risk_reduction_pp")
        custom = result["custom_scenario"]
        self.assertEqual(custom["baseline_probability"], custom["simulated_probability"])
        delta = expit(85e-6) - expit(75e-6)
        self.assertEqual(custom["arr"], round(-delta, 10))
        self.assertEqual(custom["delta_modeled_risk"], round(delta, 6))
        self.assertNotEqual(custom["delta_modeled_risk"], 0)
        unchanged = evaluate_input_scenarios(FEATURES, model, {"bi": 75})["custom_scenario"]
        self.assertEqual([json.dumps(unchanged[key]) for key in keys], ["0.0"] * len(keys))

    def test_simulation_imputes_missing_targets_and_preserves_unchanged_risk(self):
        result = simulate_rehab_interventions({"age": 62}, BUNDLE, {"age": 90})
        self.assertEqual(result["custom_scenario"]["arr"], 0)
        self.assertNotIn("nnt_equiv", result["custom_scenario"])
        tug, bi = result["scenarios"][:2]
        self.assertEqual(tug["applied_changes"], {"tug": {"from": 17.0, "to": 14.0}})
        self.assertEqual(bi["applied_changes"], {"bi": {"from": 75.0, "to": 85.0}})
        with self.assertRaisesRegex(ValueError, "finite"):
            simulate_rehab_interventions(FEATURES, BUNDLE, {"tug": float("nan")})


class APITests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = ClinicalRepository(Path(tmp.name) / "api.db", master_key=KEY)
        self.state = AppState(repo=repo, active_model=deepcopy(BUNDLE), demo_mode=True)

    def request(self, path, payload=None, *, method="POST", token=None):
        headers = {"authorization": f"Bearer {token}"} if token else None
        code, body, media = handle_api_request(path, {} if payload is None else payload, headers, method, self.state)
        return code, json.loads(body) if media.startswith("application/json") else body.decode()

    def login(self, role):
        code, result = self.request("/api/auth/login", {"username": f"{role}_demo", "password": DEMO_PASSWORDS[role]})
        self.assertEqual(code, 200)
        self.assertEqual(result["user"]["role"], role)
        return result["token"]

    def test_app_state_uses_configured_database_and_persists_demo_seed(self):
        path = self.state.repo.db_path.parent / "configured.db"
        with patch.dict(os.environ, {"LIFESPACE_DB_PATH": str(path), "LIFESPACE_MASTER_KEY": KEY.hex(), "LIFESPACE_DEMO_MODE": "1"}):
            state = AppState(active_model=deepcopy(BUNDLE))
        self.assertEqual(state.repo.db_path, path)
        self.assertTrue(path.is_file())
        reopened = ClinicalRepository(path, master_key=KEY)
        self.assertEqual([p["visit_count"] for p in reopened.list_patients(NURSE)], [3, 3, 2])
        self.assertEqual(sum(row["action"] == "ASSESSMENT_SAVE" for row in reopened.list_audit_log()), 8)

    def test_demo_environment_override_and_health(self):
        location = self.state.repo.db_path.parent
        with patch.dict(os.environ, {"LIFESPACE_DEMO_MODE": "1"}):
            clinical = AppState(db_path=location / "clinical.db", active_model=BUNDLE, demo_mode=False)
            implicit_demo = AppState(db_path=location / "demo.db", active_model=BUNDLE)
        for state, expected in ((clinical, False), (implicit_demo, True), (None, False)):
            code, body, _ = handle_api_request("/api/health", {}, method="GET", state=state)
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(body), {"status": "ok", "offline": True, "demo_mode": expected})
        self.assertEqual(clinical.repo.list_patients(NURSE), [])
        self.assertIsNone(clinical.repo.authenticate("nurse_demo", DEMO_PASSWORDS["nurse"]))
        self.assertEqual({p["study_id"] for p in implicit_demo.repo.list_patients(NURSE)},
                         {"IMMU-2026-001", "IMMU-2026-002", "IMMU-2026-003"})
        self.assertTrue(implicit_demo.repo.authenticate("nurse_demo", DEMO_PASSWORDS["nurse"]))

    def test_reopening_demo_db_with_clinical_app_disables_demo_logins(self):
        clinical = AppState(repo=self.state.repo, active_model=BUNDLE, demo_mode=False)
        code, _, _ = handle_api_request("/api/auth/login", {
            "username": "admin_demo", "password": DEMO_PASSWORDS["admin"],
        }, state=clinical)
        self.assertEqual(code, 401)

    def test_non_loopback_requires_explicit_opt_in_before_opening_database(self):
        path = self.state.repo.db_path.parent / "must-not-create.db"
        with self.assertRaisesRegex(ValueError, "HTTP has no TLS"):
            run_server(host="0.0.0.0", port=0, db_path=path)
        self.assertFalse(path.exists())
        # Keep the actual socket bind and shutdown. Stop before serving requests.
        with patch.object(HTTPServer, "serve_forever", autospec=True) as serve, patch.object(
            HTTPServer, "server_bind", autospec=True, side_effect=HTTPServer.server_bind,
        ) as bind:
            try:
                run_server(host="0.0.0.0", port=0, db_path=path, demo_mode=False, allow_non_loopback=True)
            except PermissionError as exc:
                # macOS sandbox can deny bind itself. Still require the real bind
                # attempt with explicit opt-in and verify socket cleanup on denial.
                if sys.platform != "darwin" or exc.errno != errno.EPERM or not bind.called:
                    raise
                serve.assert_not_called()
                server = bind.call_args.args[0]
            else:
                server = serve.call_args.args[0]
        bind.assert_called_once_with(server)
        self.assertEqual(server.server_address[0], "0.0.0.0")
        self.assertEqual(server.socket.fileno(), -1)

    def test_login_me_logout_and_error_codes(self):
        self.assertEqual(self.request("/api/auth/login", {"username": "admin_demo", "password": "wrong"})[0], 401)
        self.assertEqual(self.request("/api/auth/login", {"password": "wrong"})[0], 400)
        self.assertEqual(self.request("/api/auth/me", method="GET")[0], 401)
        token = self.login("nurse")
        code, me = self.request("/api/auth/me", token=token, method="GET")
        self.assertEqual(code, 200)
        self.assertEqual(me["permissions"], sorted(ROLE_PERMISSIONS["nurse"]))
        self.assertEqual(self.request("/api/auth/logout", token=token)[0], 200)
        self.assertEqual(self.request("/api/auth/me", token=token, method="GET")[0], 401)
        self.assertEqual(self.request("/api/unknown", token=token, method="GET")[0], 404)

    def test_patient_save_list_trajectory_and_pii_response(self):
        nurse, researcher = self.login("nurse"), self.login("researcher")
        payload = {"study_id": "NEW-42", "visit_date": "2026-04-15", "visit_label": "One",
                   "record": {"lsa_total": 68, "notes": [{"Phone": "protected"}]}}
        self.assertEqual(self.request("/api/patients/save", payload, token=researcher)[0], 403)
        code, blocked = self.request("/api/patients/save", payload, token=nurse)
        self.assertEqual(code, 400)
        self.assertTrue(blocked["pii_blocked"])
        self.assertEqual(blocked["violations"], ["root.notes[0].Phone"])
        self.assertNotIn("protected", blocked["error"])
        payload["record"].pop("notes")
        self.assertEqual(self.request("/api/patients/save", payload, token=nurse)[0], 200)
        payload.update(visit_date="2026-05-15", record={"lsa_total": 52})
        code, saved = self.request("/api/patients/save", payload, token=nurse)
        self.assertEqual((code, saved["alert_level"], saved["delta_lsa_prev"]), (200, "red", -16))
        path = "/api/patients/NEW%2D42/trajectory"
        code, trajectory = self.request(path, method="GET", token=researcher)
        self.assertEqual((code, trajectory["n_visits"], trajectory["net_change"]), (200, 2, -16))
        code, listing = self.request("/api/patients?limit=1", method="GET", token=nurse)
        self.assertEqual((code, listing["patients"][0]["study_id"]), (200, "NEW-42"))
        self.assertEqual(len(listing["patients"]), 1)
        self.assertEqual(self.request("/api/patients/MISSING-99/trajectory", method="GET", token=nurse)[0], 404)
        self.assertEqual(self.request("/api/patients/13800138000/trajectory", method="GET", token=nurse)[0], 400)

    def test_stateless_and_authenticated_simulation(self):
        self.assertEqual(self.request("/api/simulate", {"patient_features": FEATURES})[0], 200)
        token = self.login("nurse")
        code, simulated = self.request("/api/simulate", {"features": FEATURES, "custom_modifications": {"bi": 95}},
                                       token=token)
        self.assertEqual(code, 200)
        self.assertEqual(simulated["baseline_risk"]["model_name"], BUNDLE["model_name"])
        self.assertGreater(simulated["custom_scenario"]["arr"], 0)
        self.assertEqual(self.request("/api/simulate", {"features": FEATURES}, token="wrong")[0], 401)

    def test_train_and_load_authorization_and_audit(self):
        nurse, researcher, admin = [self.login(role) for role in ("nurse", "researcher", "admin")]
        for path, payload in (("/api/train", {}), ("/api/load-model", BUNDLE)):
            self.assertEqual(self.request(path, payload)[0], 401)
            self.assertEqual(self.request(path, payload, token=nurse)[0], 403)
        self.assertEqual(self.request("/api/load-model", BUNDLE, token=researcher)[0], 403)
        self.assertEqual(self.state.active_model, BUNDLE)
        self.assertFalse(any(row["action"] in {"MODEL_TRAIN", "MODEL_LOAD", "MODEL_EXPORT"} for row in self.state.repo.list_audit_log()))
        code, trained = self.request("/api/train", {}, token=researcher)
        self.assertEqual(code, 200, trained)
        self.assertEqual(self.state.active_model, trained["model_bundle"])
        self.assertEqual(self.request("/api/export-model", token=researcher)[1], trained["model_bundle"])
        loaded = {**BUNDLE, "model_name": "Authorized replacement"}
        self.assertEqual(self.request("/api/load-model", loaded, token=admin), (200, {"model_bundle": loaded}))
        self.assertEqual(self.state.active_model, loaded)
        result = self.request("/api/simulate", {"features": FEATURES}, token=nurse)[1]
        self.assertEqual(result["baseline_risk"]["model_name"], loaded["model_name"])
        logs = self.state.repo.list_audit_log()
        self.assertEqual([(row["action"], row["actor_role"]) for row in logs[:3]],
                         [("MODEL_LOAD", "admin"), ("MODEL_EXPORT", "researcher"), ("MODEL_TRAIN", "researcher")])
        self.assertTrue(self.state.repo.verify_audit_chain()["valid"])

    def test_evaluation_and_report_validate_total_and_language(self):
        for route in ("/api/report", "/api/evaluate"):
            for score in (121, -1):
                self.assertEqual(self.request(route, {"record": {"lsa_total": score}})[0], 400)
        status, html = self.request("/api/report", {"record": {}, "lang": 'en" onclick="alert(1)'})
        self.assertEqual(status, 200)
        self.assertIn('<html lang="en">', html)

    def test_loaded_model_is_used_by_all_prediction_endpoints(self):
        admin, nurse = self.login("admin"), self.login("nurse")
        record = {"lsa_total": 68, "bi": 80}
        payload = {"record": record, "lang": "en"}
        code, original = self.request("/api/evaluate", payload)
        self.assertEqual(code, 200)
        loaded = {
            "model_name": "Loaded Barthel equation",
            "intercept_raw": -1.0,
            "selected_features": ["bi"],
            "coefficients_raw": {"bi": 0.04},
            "train_medians": {"bi": 70.0},
        }
        expected = predict_individual_risk({"bi": 80}, loaded)
        probability = expected["predicted_probability"]
        self.assertNotEqual(original["risk"]["predicted_probability"], probability)
        self.assertEqual(self.request("/api/load-model", loaded, token=admin), (200, {"model_bundle": loaded}))

        code, evaluated = self.request("/api/evaluate", payload)
        self.assertEqual((code, evaluated["risk"]), (200, expected))
        code, report = self.request("/api/report", payload)
        self.assertEqual(code, 200)
        self.assertIn(loaded["model_name"], report)
        self.assertIn(f"{probability * 100:.1f}%", report)
        for method in ("GET", "POST"):
            self.assertEqual(self.request("/api/export-model", method=method)[0], 401)
            self.assertEqual(self.request("/api/export-model", method=method, token=nurse)[0], 403)
            for token in (self.login("researcher"), admin):
                self.assertEqual(self.request("/api/export-model", method=method, token=token), (200, loaded))
        for token in (None, nurse):
            code, simulated = self.request("/api/simulate", {"record": record}, token=token)
            self.assertEqual((code, simulated["baseline_risk"]), (200, expected))

        code, saved = self.request("/api/patients/save", {
            "study_id": "MODEL-42", "visit_date": "2026-04-15", "record": record,
        }, token=nurse)
        self.assertEqual((code, saved["predicted_risk"]), (200, probability))
        code, listing = self.request("/api/patients?limit=1", method="GET", token=nurse)
        patient = listing["patients"][0]
        self.assertEqual((code, patient["study_id"], patient["latest_risk"]), (200, "MODEL-42", probability))

    def test_saved_stroke_duration_uses_loaded_median_and_preserves_zero(self):
        admin, nurse = self.login("admin"), self.login("nurse")
        feature = "stroke_duration_months"
        for month, median in enumerate((8.0, 48.0), start=4):
            model = {
                "intercept_raw": -2.0,
                "selected_features": [feature],
                "coefficients_raw": {feature: 0.1},
                "train_medians": {feature: median},
            }
            self.assertEqual(self.request("/api/load-model", model, token=admin)[0], 200)
            cases = (({}, median), ({feature: None}, median), ({feature: 0.0}, 0.0))
            for day, (fields, effective) in enumerate(cases, start=1):
                with self.subTest(median=median, fields=fields):
                    code, saved = self.request("/api/patients/save", {
                        "study_id": "DURATION-42", "visit_date": f"2026-{month:02d}-{day:02d}",
                        "record": {"lsa_total": 68, **fields},
                    }, token=nurse)
                    expected = round(float(expit(-2.0 + 0.1 * effective)), 4)
                    self.assertEqual((code, saved["predicted_risk"]), (200, expected))

    def test_evaluate_blocks_integer_float_pii_and_accepts_decimal_measurements(self):
        pii = 13800138000.0
        code, blocked = self.request("/api/evaluate", {"record": {"lsa_total": 68, "tug": pii}})
        self.assertEqual(code, 400, blocked)
        self.assertTrue(blocked["pii_blocked"])
        self.assertEqual(blocked["violations"], ["root.record.tug"])
        self.assertNotIn(str(int(pii)), json.dumps(blocked))
        code, evaluated = self.request("/api/evaluate", {
            "record": {"lsa_total": 68, "tug": 17.5, "bi": 11.164932120302067},
        })
        self.assertEqual(code, 200, evaluated)

    def test_invalid_bundle_load_cannot_replace_model_or_log_success(self):
        admin = self.login("admin")
        for invalid in ({}, {**BUNDLE, "intercept_raw": float("inf")}, {**BUNDLE, "train_medians": {}}):
            self.assertEqual(self.request("/api/load-model", invalid, token=admin)[0], 400)
        self.assertEqual(self.state.active_model, BUNDLE)
        self.assertNotIn("MODEL_LOAD", [row["action"] for row in self.state.repo.list_audit_log()])

    def test_pii_blocked_on_stateless_assessment_and_report(self):
        for path, record in (
            ("/api/evaluate", {"patientName": "Private Person"}),
            ("/api/report", {"nested": {"phone_number": "clinic-contact"}}),
            ("/api/evaluate", {"notes": "138-0013-8000"}),
        ):
            with self.subTest(path=path, field=list(record)):
                code, response = self.request(path, {"record": record})
                self.assertEqual(code, 400)
                self.assertTrue(response["pii_blocked"])
                self.assertNotIn(str(next(iter(record.values()))), json.dumps(response))

    def test_batch_csv_screens_headers_and_all_rows_before_parsing(self):
        for csv_text, secret in (
            ('\ufeffage," patientName ",lsa_total\n65,Private Person,63', "Private Person"),
            ('age,lsa_total,notes\n' + '65,63,ordinary\n' * 25 + '65,63,110105491231002', "110105491231002"),
            ('age,lsa_total,notes\n65,63,138-0013-8000', "138-0013-8000"),
        ):
            code, result = self.request("/api/batch-score", {"csv_text": csv_text})
            self.assertEqual(code, 400)
            self.assertTrue(result["pii_blocked"])
            self.assertNotIn(secret, json.dumps(result))
        code, result = self.request("/api/batch-score", {"csv_text": "patient_id,lsa_total,tug,gds15,bi\n"
                                                                   "CASE-001,121,-1,16,150"})
        self.assertEqual(code, 200, result)
        self.assertEqual(result["qc"]["out_of_range_counts"], {"lsa_total": 1, "bi": 1, "tug": 1, "gds15": 1})
        self.assertTrue(pd.read_csv(StringIO(result["scored_csv"])).drop(columns="patient_id").isna().all().all())

    def test_scientific_precision_csv_accepted_but_integer_identifier_is_blocked(self):
        csv_text = "bi,lsa_total\n11.164932120302067,50"
        code, result = self.request("/api/batch-score", {"csv_text": csv_text})
        self.assertEqual(code, 200, result)
        self.assertEqual(result["qc"]["n_rows"], 1)
        code, result = self.request("/api/batch-score", {"csv_text": "bi,lsa_total\n13800138000.0,50"})
        self.assertEqual(code, 400)
        self.assertTrue(result["pii_blocked"])

    def test_training_csv_pii_cannot_replace_model(self):
        token = self.login("researcher")
        code, result = self.request("/api/train", {"csv_text": "patientName,lsa_total\nPrivate Person,30"}, token=token)
        self.assertEqual(code, 400)
        self.assertTrue(result["pii_blocked"])
        self.assertNotIn("Private Person", json.dumps(result))
        self.assertEqual(self.state.active_model, BUNDLE)

    def test_recalibration_preview_apply_and_role_restrictions(self):
        nurse, researcher = self.login("nurse"), self.login("researcher")
        payload = {"csv_text": shifted_cohort().to_csv(index=False), "method": "intercept_only"}
        self.assertEqual(self.request("/api/model/recalibrate", payload, token=nurse)[0], 403)
        code, preview = self.request("/api/model/recalibrate", payload, token=researcher)
        self.assertEqual(code, 200)
        self.assertFalse(preview["applied_to_active"])
        self.assertEqual(self.state.active_model, BUNDLE)
        code, applied = self.request("/api/model/recalibrate", {**payload, "apply_to_active": True}, token=researcher)
        self.assertEqual(code, 200)
        self.assertTrue(applied["applied_to_active"])
        self.assertEqual(self.state.active_model, preview["updated_bundle"])
        code, demo = self.request("/api/model/recalibrate", {}, token=researcher)
        self.assertEqual(code, 200)
        self.assertEqual(demo["updated_bundle"]["recalibration_metadata"]["n_external"], 450)

    def test_benchmark_endpoint_with_csv_and_role_restrictions(self):
        path = "/api/model/benchmark"
        demo = generate_demo_cohort(95, seed=2027)
        payload = {"csv_text": demo.to_csv(index=False), "outer_splits": 2, "inner_splits": 2, "n_bootstrap": 7}
        self.assertEqual(self.request(path, payload)[0], 401)
        self.assertEqual(self.request(path, payload, token=self.login("nurse"))[0], 403)
        code, result = self.request(path, payload, token=self.login("researcher"))
        self.assertEqual(code, 200)
        self.assertEqual((result["n_samples"], len(result["models"])), (95, 4))

    def test_feedback_rbac_pii_and_audit_routes(self):
        nurse, researcher, admin = [self.login(role) for role in ("nurse", "researcher", "admin")]
        payload = {"category": "UX", "rating": 5, "screen_context": "assessment", "comment_text": "a@example.test"}
        code, blocked = self.request("/api/feedback", payload, token=nurse)
        self.assertEqual(code, 400)
        self.assertTrue(blocked["pii_blocked"])
        self.assertNotIn("a@example.test", blocked["error"])
        payload["comment_text"] = "Clear labels"
        self.assertEqual(self.request("/api/feedback", payload, token=researcher)[0], 403)
        self.assertEqual(self.request("/api/feedback", payload, token=nurse)[0], 200)
        code, feedback = self.request("/api/feedback", method="GET", token=researcher)
        self.assertEqual((code, len(feedback["feedback"])), (200, 1))
        self.assertEqual(self.request("/api/audit/logs", method="GET", token=nurse)[0], 403)
        self.assertEqual(self.request("/api/audit/verify", method="GET", token=nurse)[0], 403)
        self.assertTrue(self.request("/api/audit/verify", method="GET", token=researcher)[1]["valid"])
        for token in (admin, researcher):
            code, found = self.request("/api/audit/logs?limit=1", method="GET", token=token)
            self.assertEqual(code, 200)
            self.assertEqual(found["logs"][0]["action"], "FEEDBACK_SUBMIT")

    def test_demo_session_tags_new_http_visits_and_excludes_from_export(self):
        nurse, researcher = self.login("nurse"), self.login("researcher")
        payload = {"study_id": "NEW-99", "visit_date": "2026-06-10", "is_demo": False,
                   "record": {"lsa_total": 66, "synthetic_demo": False}}
        self.assertEqual(self.request("/api/patients/save", payload, token=nurse)[0], 200)
        visit = self.state.repo.get_patient_trajectory("NEW-99", RESEARCHER)["visits"][0]
        self.assertEqual(visit["is_demo"], 1)
        self.assertTrue(visit["record"]["synthetic_demo"])
        for suffix, size in (("", 0), ("?include_synthetic=true", 4)):
            code, csv = self.request("/api/cohort/export-db" + suffix, method="GET", token=researcher)
            self.assertEqual(code, 200)
            self.assertEqual(pd.read_csv(StringIO(csv)).synthetic_demo.tolist(), [1]*size)

    def test_cohort_export_endpoint(self):
        path = "/api/cohort/export-db"
        self.assertEqual(self.request(path, method="GET", token=self.login("nurse"))[0], 403)
        token = self.login("researcher")
        for suffix, n in (("", 0), ("?include_synthetic=true", 3), ("?latest_only=false&include_synthetic=true", 8)):
            code, csv = self.request(path + suffix, method="GET", token=token)
            self.assertEqual(code, 200)
            exported = pd.read_csv(StringIO(csv))
            self.assertEqual(len(exported), n)
            self.assertIn("synthetic_demo", exported)
            self.assertEqual(exported.synthetic_demo.tolist(), [1] * n)
            self.assertNotIn("IMMU-2026", csv)

    def test_oversized_content_length_returns_413_before_reading_body(self):
        client, server = socket.socketpair()
        with client, server:
            handler = make_handler(self.state)
            self.assertEqual(handler.timeout, 30)
            client.sendall(f"POST /api/report HTTP/1.0\r\nContent-Length: {MAX_REQUEST_BODY_BYTES + 1}\r\n\r\n".encode())
            client.shutdown(socket.SHUT_WR)
            handler(server, ("local", 0), None)
            with HTTPResponse(client) as response:
                response.begin()
                self.assertEqual(response.status, 413)
                self.assertIn("error", json.load(response))

    def test_real_http_handlers_forward_method_headers_and_download(self):
        handler = make_handler(self.state)
        try:
            server = HTTPServer(("127.0.0.1", 0), handler)
        except PermissionError as exc:
            if sys.platform != "darwin" or exc.errno != errno.EPERM:
                raise
            # On hosts denying TCP bind, exercise the same urllib and HTTP
            # handlers over connected kernel sockets without a listening port.
            server = HTTPServer(("127.0.0.1", 0), handler, bind_and_activate=False)
            self.addCleanup(server.server_close)

            def connect(connection):
                address = (connection.host, connection.port)
                self.assertEqual(address, ("127.0.0.1", 80))
                client, peer = socket.socketpair()
                client.settimeout(connection.timeout)
                worker = Thread(target=server.process_request, args=(peer, address))
                worker.start()
                self.addCleanup(worker.join, 3)
                connection.sock = client

            transport = patch.object(HTTPConnection, "connect", connect)
            transport.start()
            self.addCleanup(transport.stop)
            url = "http://127.0.0.1"
        else:
            worker = Thread(target=server.serve_forever)
            worker.start()
            self.addCleanup(server.server_close)
            self.addCleanup(worker.join, 3)
            self.addCleanup(server.shutdown)
            url = f"http://127.0.0.1:{server.server_port}"
        urlopen = build_opener(ProxyHandler({})).open
        with self.assertRaises(HTTPError) as caught:
            urlopen(url + "/api/patients", timeout=5)
        with caught.exception as response:
            self.assertEqual(response.code, 401, response.read().decode())
            self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
        login = Request(url + "/api/auth/login", data=json.dumps({
            "username": "researcher_demo", "password": DEMO_PASSWORDS["researcher"],
        }).encode(), headers={"Content-Type": "application/json"})
        with urlopen(login, timeout=5) as response:
            token = json.load(response)["token"]
            self.assertEqual(response.headers["Cache-Control"], "no-store")
        headers = {"Authorization": f"Bearer {token}"}
        with urlopen(Request(url + "/api/patients/IMMU-2026-001/trajectory", headers=headers), timeout=5) as response:
            self.assertEqual(json.load(response)["n_visits"], 3)
        with urlopen(Request(url + "/api/cohort/export-db?include_synthetic=true", headers=headers), timeout=5) as response:
            self.assertIn("attachment;", response.headers["Content-Disposition"])
            self.assertIn(b"COHORT-0001", response.read())
        with self.assertRaises(HTTPError) as caught:
            urlopen(Request(url + "/api/auth/login", data=b"{"), timeout=5)
        with caught.exception as response:
            self.assertEqual(response.code, 400)


if __name__ == "__main__":
    unittest.main()

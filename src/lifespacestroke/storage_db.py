"""Transactional SQLite storage for pseudonymous longitudinal clinical records."""

from __future__ import annotations

from contextlib import closing, contextmanager
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from time import monotonic, sleep
from typing import Any, Iterator

import pandas as pd

from .clinical_profile import build_webber_profile
from .prediction_model import DEFAULT_PREDICTORS, _fit_demo_model, predict_individual_risk
from .scoring_lsa import evaluate_lsa_change
from .scoring_scales import score_patient_record
from .security_auth import (
    FieldCipher, PermissionDeniedError, ROLE_PERMISSIONS, hash_password, validate_no_pii,
    validate_study_id, verify_password,
)


_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, role TEXT NOT NULL,
    department TEXT NOT NULL, password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS patients (
    study_id TEXT PRIMARY KEY NOT NULL, enrollment_date TEXT NOT NULL, created_by TEXT NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, encrypted_demographics BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS visits (
    visit_id INTEGER PRIMARY KEY AUTOINCREMENT, study_id TEXT NOT NULL REFERENCES patients(study_id),
    visit_date TEXT NOT NULL, visit_label TEXT NOT NULL, lsa_total REAL NOT NULL,
    lsa_restricted INTEGER NOT NULL, predicted_risk REAL NOT NULL, risk_tier TEXT NOT NULL,
    delta_lsa_prev REAL, alert_level TEXT NOT NULL, encrypted_payload BLOB NOT NULL,
    recorded_by TEXT NOT NULL, created_at TEXT NOT NULL,
    is_demo INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1))
);
CREATE INDEX IF NOT EXISTS visits_timeline ON visits(study_id, visit_date, visit_id);
CREATE TABLE IF NOT EXISTS audit_log (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, timestamp_utc TEXT NOT NULL, actor_username TEXT NOT NULL,
    actor_role TEXT NOT NULL, action TEXT NOT NULL, resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL, status TEXT NOT NULL, details_json TEXT NOT NULL,
    prev_hash TEXT NOT NULL, entry_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS clinical_feedback (
    feedback_id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, actor_username TEXT NOT NULL,
    actor_role TEXT NOT NULL, category TEXT NOT NULL, rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
    screen_context TEXT NOT NULL, comment_text TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open'
);
"""
_AUDIT_FIELDS = (
    "seq", "timestamp_utc", "actor_username", "actor_role", "action", "resource_type",
    "resource_id", "status", "details_json", "prev_hash",
)
_GENESIS_HASH = "0" * 64
_SQLITE_TIMEOUT = 15
_PUBLIC_USER_FIELDS = ("user_id", "username", "role", "department", "active", "created_at")
_DEMO_ACCOUNTS = (
    ("nurse_demo", "Nurse#2026!", "nurse", "Neurology Rehab Ward"),
    ("researcher_demo", "Research#2026!", "researcher", "Nursing Research Unit"),
    ("admin_demo", "Admin#2026!", "admin", "Clinical Data Governance"),
)
DEMO_USERNAMES = frozenset(account[0] for account in _DEMO_ACCOUNTS)

# Require the same password-derivation work for missing and existing accounts.
_UNKNOWN_PASSWORD_HASH = "pbkdf2_sha256$200000$" + "00" * 16 + "$" + "00" * 32
_DEMOGRAPHICS = (
    "age", "sex", "education", "housing", "residence", "monthly_income", "insurance", "stroke_type",
)
_EDUCATION_CODES = {"illiterate": 0, "primary": 1, "secondary_plus": 2}
_ALERT_PRIORITY = {"neutral": 0, "green": 1, "amber": 2, "red": 3}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _audit_hash(values: tuple) -> str:
    return hashlib.sha256("|".join(map(str, values)).encode("utf-8")).hexdigest()


def _visit_aad(row: sqlite3.Row) -> str:
    return f"visit:{row['study_id']}:{row['visit_id']}:{row['visit_date']}"


def _patient_to_model_features(p: dict[str, Any]) -> dict[str, Any]:
    return {
        "age": p.get("age"),
        "sex_male": 1 if str(p.get("sex", "")).lower() in {"male", "1", "男"} else 0,
        "education_code": _EDUCATION_CODES.get(str(p.get("education_stratum", "secondary_plus")), 2),
        "housing_stairs": 1 if str(p.get("housing", "")).lower() in {"stairs", "walkup", "步梯"} else 0,
        "residence_rural": 1 if str(p.get("residence", "")).lower() in {"rural", "农村"} else 0,
        "monthly_income": p.get("monthly_income"),
        "assistive_device": 1 if p.get("assistive_device") else 0,
        "stroke_hemorrhagic": 1 if str(p.get("stroke_type", "")).lower() in {"hemorrhagic", "出血"} else 0,
        "stroke_duration_months": p.get("stroke_duration_months"),
        "nihss": p.get("nihss"),
        "comorbidity_count": p.get("comorbidity_count"),
        "fall_history_1yr": 1 if p.get("fall_history_1yr") else 0,
        "bmi": p.get("bmi"),
        "bi": p.get("bi_total"),
        "tug": p.get("tug_seconds"),
        "mmse": p.get("mmse_score"),
        "gds15": p.get("gds15_total"),
        "mfes": p.get("mfes_mean"),
        "ssrs": p.get("ssrs_total"),
    }


class ClinicalRepository:
    """One short-lived connection per unit of work, with serialized audited writes."""

    def __init__(
        self, db_path: str | Path, key_path: str | Path | None = None, master_key: bytes | None = None,
        demo_mode: bool = False,
    ):
        self.demo_mode = demo_mode
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        self.cipher = FieldCipher(master_key) if master_key is not None else FieldCipher.from_key_file(
            Path(key_path) if key_path is not None else self.db_path.with_suffix(self.db_path.suffix + ".key")
        )
        try:
            descriptor = os.open(self.db_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(descriptor)
        with closing(self._connect()) as conn:
            self._enable_wal(conn)
            conn.executescript(_SCHEMA)
        self._migrate_visit_aad()
        if self.demo_mode:
            self.seed_demo_accounts()

    def _migrate_visit_aad(self) -> None:
        """Upgrade legacy date-bound records atomically, with no legacy fallback on reads."""
        with self._transaction(write=True) as conn:
            if not any(row["name"] == "is_demo" for row in conn.execute("PRAGMA table_info(visits)")):
                conn.execute("ALTER TABLE visits ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0 "
                             "CHECK (is_demo IN (0, 1))")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version == 1:
                return
            if version != 0:
                raise ValueError("Unsupported clinical database schema version.")
            for row in conn.execute("SELECT visit_id, study_id, visit_date, encrypted_payload FROM visits"):
                payload = self.cipher.decrypt_json(
                    row["encrypted_payload"], f"visit:{row['study_id']}:{row['visit_date']}",
                )
                conn.execute("UPDATE visits SET encrypted_payload = ? WHERE visit_id = ?", (
                    self.cipher.encrypt_json(payload, _visit_aad(row)), row["visit_id"],
                ))
            conn.execute("PRAGMA user_version = 1")

    def seed_demo_accounts(self) -> None:
        """Initialize the published demo logins only in an empty demo repository."""
        with self._transaction(write=True) as conn:
            if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None:
                for username, password, role, department in _DEMO_ACCOUNTS:
                    self._insert_user(conn, username, password, role, department)

    @staticmethod
    def _enable_wal(conn: sqlite3.Connection) -> None:
        # A concurrent journal-mode transition can return SQLITE_BUSY
        # immediately, before SQLite's per-connection busy timeout applies.
        deadline = monotonic() + _SQLITE_TIMEOUT
        while True:
            try:
                mode = conn.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            except sqlite3.OperationalError as exc:
                code = getattr(exc, "sqlite_errorcode", None)
                busy = code == sqlite3.SQLITE_BUSY if code is not None else str(exc) == "database is locked"
                if not busy or monotonic() >= deadline:
                    raise
                sleep(0.025)
            else:
                if mode != "wal":
                    raise RuntimeError("SQLite could not enable WAL mode.")
                return

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=_SQLITE_TIMEOUT, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @contextmanager
    def _transaction(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield conn

    def _append_audit(
        self, conn: sqlite3.Connection, actor_username: str, actor_role: str, action: str,
        resource_type: str, resource_id: str, status: str = "ok", details: dict | None = None,
    ) -> None:
        values = (actor_username, actor_role, action, resource_type, str(resource_id), status)
        if any("|" in value for value in values):
            raise ValueError("Audit fields may not contain the hash separator.")
        validate_no_pii(list(values) + [details], "audit")
        details_json = json.dumps(details or {}, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        previous = conn.execute("SELECT entry_hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
        prev_hash = previous["entry_hash"] if previous else _GENESIS_HASH
        fields = (_now(), *values, details_json, prev_hash)
        cursor = conn.execute(
            """INSERT INTO audit_log (timestamp_utc, actor_username, actor_role, action, resource_type,
                resource_id, status, details_json, prev_hash, entry_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '')""",
            fields,
        )
        seq = cursor.lastrowid
        conn.execute("UPDATE audit_log SET entry_hash = ? WHERE seq = ?", (_audit_hash((seq, *fields)), seq))

    def append_audit(
        self, actor_username: str, actor_role: str, action: str, resource_type: str,
        resource_id: str, status: str = "ok", details: dict | None = None,
    ) -> None:
        with self._transaction(write=True) as conn:
            self._append_audit(conn, actor_username, actor_role, action, resource_type, resource_id, status, details)

    def verify_audit_chain(self) -> dict:
        with self._transaction() as conn:
            return self._verify_audit(conn)

    @staticmethod
    def verify_audit_file(db_path: str | Path) -> dict:
        """Inspect a checkpointed database without creating keys, journals or WAL sidecars."""
        path = Path(db_path).resolve(strict=True)
        # mode=ro alone can create -shm and -wal. Immutable readers ignore WAL
        # commits, so fail closed if a journal is present or the file changes.
        def snapshot():
            for suffix in ("-wal", "-journal"):
                journal = Path(str(path) + suffix)
                if journal.exists() and journal.stat().st_size:
                    raise sqlite3.OperationalError("Close database writers and checkpoint before verification.")
            info = path.stat()
            return info.st_ino, info.st_size, info.st_mtime_ns

        before = snapshot()
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
            conn.row_factory = sqlite3.Row
            result = ClinicalRepository._verify_audit(conn)
        if snapshot() != before:
            raise sqlite3.OperationalError("Database changed during verification.")
        return result

    @staticmethod
    def _verify_audit(conn: sqlite3.Connection) -> dict:
        rows = conn.execute("SELECT * FROM audit_log ORDER BY seq").fetchall()
        counter = conn.execute("SELECT seq FROM sqlite_sequence WHERE name = 'audit_log'").fetchone()
        result = {
            "valid": True, "total_entries": len(rows), "broken_seq": None, "reason": None,
            "latest_hash": rows[-1]["entry_hash"] if rows else _GENESIS_HASH,
        }
        previous = _GENESIS_HASH
        for expected, row in enumerate(rows, start=1):
            if row["seq"] != expected:
                return dict(result, valid=False, broken_seq=expected, reason="sequence_gap")
            if row["prev_hash"] != previous:
                return dict(result, valid=False, broken_seq=expected, reason="previous_hash_mismatch")
            if row["entry_hash"] != _audit_hash(tuple(row[key] for key in _AUDIT_FIELDS)):
                return dict(result, valid=False, broken_seq=expected, reason="entry_hash_mismatch")
            previous = row["entry_hash"]
        if counter and counter["seq"] > len(rows):
            return dict(result, valid=False, broken_seq=len(rows) + 1, reason="missing_tail")
        return result

    @staticmethod
    def _insert_user(conn: sqlite3.Connection, username: str, password: str, role: str, department: str) -> dict:
        cursor = conn.execute(
            "INSERT INTO users (username, role, department, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
            (username, role, department, hash_password(password), _now()),
        )
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (cursor.lastrowid,)).fetchone()
        return {field: row[field] for field in _PUBLIC_USER_FIELDS}

    def bootstrap_admin(self, username: str, password: str, department: str) -> dict:
        validate_study_id(username)
        validate_no_pii({"department": department})
        if self.demo_mode or username in DEMO_USERNAMES:
            raise ValueError("Admin bootstrap requires a non-demo repository and username.")
        if not isinstance(password, str) or not password or not isinstance(department, str):
            raise ValueError("A valid password and department are required.")
        with self._transaction(write=True) as conn:
            if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                raise ValueError("Users already exist.")
            user = self._insert_user(conn, username, password, "admin", department)
            self._append_audit(conn, username, "admin", "ADMIN_BOOTSTRAP", "user", str(user["user_id"]))
            return user

    def authenticate(self, username: str, password: str) -> dict | None:
        with self._transaction() as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        verified = verify_password(password, row["password_hash"] if row else _UNKNOWN_PASSWORD_HASH)
        if verified and row and row["active"]:
            self.append_audit(row["username"], row["role"], "LOGIN_SUCCESS", "user", str(row["user_id"]))
            return {field: row[field] for field in _PUBLIC_USER_FIELDS}
        self.append_audit("anonymous", "anonymous", "LOGIN_FAILED", "user", "", status="denied")
        return None

    def create_user(self, username: str, password: str, role: str, department: str, actor: dict) -> dict:
        if "user:manage" not in ROLE_PERMISSIONS.get(actor.get("role"), ()):
            raise PermissionDeniedError("Permission denied.")
        validate_study_id(username)
        validate_no_pii({"department": department})
        if role not in ROLE_PERMISSIONS or not isinstance(password, str) or not password or not isinstance(department, str):
            raise ValueError("A valid role, password and department are required.")
        with self._transaction(write=True) as conn:
            if conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
                raise ValueError("Username already exists.")
            user = self._insert_user(conn, username, password, role, department)
            self._append_audit(conn, actor["username"], actor["role"], "USER_CREATE", "user", str(user["user_id"]))
            return user

    def save_assessment(
        self, study_id: str, visit_date: str, visit_label: str, record: dict, scored: dict,
        profile: dict, risk: dict, actor: dict, *, is_demo: bool = False,
    ) -> dict:
        with self._transaction(write=True) as conn:
            return self._save_assessment(conn, study_id, visit_date, visit_label, record, scored, profile,
                                         risk, actor, is_demo=is_demo)

    def _save_assessment(
        self, conn: sqlite3.Connection, study_id: str, visit_date: str, visit_label: str, record: dict,
        scored: dict, profile: dict, risk: dict, actor: dict, *, is_demo: bool = False,
    ) -> dict:
        is_demo = self.demo_mode or is_demo or bool(record.get("synthetic_demo"))
        if is_demo:
            record = {**record, "synthetic_demo": True}
        validate_study_id(study_id)
        validate_no_pii(record)
        validate_no_pii({"visit_label": visit_label, "scored": scored, "profile": profile, "risk": risk})
        if not isinstance(visit_date, str) or date.fromisoformat(visit_date).isoformat() != visit_date:
            raise ValueError("Visit date must use YYYY-MM-DD.")
        if not isinstance(visit_label, str) or not visit_label.strip():
            raise ValueError("A visit label is required.")
        lsa = float(scored["lsa_total"])
        probability = float(risk["predicted_probability"])
        if not 0 <= lsa <= 120 or not 0 <= probability <= 1:
            raise ValueError("LSA total or predicted probability is out of range.")
        stamp = _now()
        demographics = self.cipher.encrypt_json(
            {field: scored.get(field) for field in _DEMOGRAPHICS}, f"patient:{study_id}",
        )
        def neighbor(ordering: str) -> sqlite3.Row | None:
            return conn.execute(
                f"""SELECT visit_id, lsa_total FROM visits WHERE study_id = ? AND visit_date {ordering} ?
                    ORDER BY visit_date {'DESC' if ordering == '<=' else 'ASC'},
                             visit_id {'DESC' if ordering == '<=' else 'ASC'} LIMIT 1""",
                (study_id, visit_date),
            ).fetchone()

        preceding, following = neighbor("<="), neighbor(">")
        longitudinal = evaluate_lsa_change(preceding["lsa_total"], lsa) if preceding else None
        delta = longitudinal["delta_lsa"] if longitudinal else None
        alert = longitudinal["alert_level"] if longitudinal else "neutral"
        conn.execute(
            """INSERT INTO patients VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(study_id) DO UPDATE SET
                    enrollment_date = MIN(patients.enrollment_date, excluded.enrollment_date),
                    updated_at = excluded.updated_at,
                    encrypted_demographics = CASE WHEN ? THEN excluded.encrypted_demographics
                                                  ELSE patients.encrypted_demographics END""",
            (study_id, visit_date, actor["username"], stamp, stamp, demographics, following is None),
        )
        cursor = conn.execute(
            """INSERT INTO visits (study_id, visit_date, visit_label, lsa_total, lsa_restricted,
                predicted_risk, risk_tier, delta_lsa_prev, alert_level, encrypted_payload,
                recorded_by, created_at, is_demo) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (study_id, visit_date, visit_label, lsa, int(scored["restricted"]), probability,
             risk["risk_tier"], delta, alert, b"", actor["username"], stamp, int(is_demo)),
        )
        visit_id = cursor.lastrowid
        payload = self.cipher.encrypt_json(
            {"record": record, "scored": scored, "profile": profile, "risk": risk},
            f"visit:{study_id}:{visit_id}:{visit_date}",
        )
        conn.execute("UPDATE visits SET encrypted_payload = ? WHERE visit_id = ?", (payload, visit_id))
        if following:
            change = evaluate_lsa_change(lsa, following["lsa_total"])
            conn.execute(
                "UPDATE visits SET delta_lsa_prev = ?, alert_level = ? WHERE visit_id = ?",
                (change["delta_lsa"], change["alert_level"], following["visit_id"]),
            )
        self._append_audit(
            conn, actor["username"], actor["role"], "ASSESSMENT_SAVE", "patient", study_id,
            details={"visit_id": visit_id},
        )
        return {
            "visit_id": visit_id, "study_id": study_id, "visit_date": visit_date, "visit_label": visit_label,
            "lsa_total": lsa, "predicted_risk": probability, "delta_lsa_prev": delta, "alert_level": alert,
            "longitudinal": longitudinal,
        }

    def get_patient_trajectory(self, study_id: str, actor: dict) -> dict:
        validate_study_id(study_id)
        with self._transaction(write=True) as conn:
            patient = conn.execute("SELECT * FROM patients WHERE study_id = ?", (study_id,)).fetchone()
            if patient is None:
                raise KeyError("Patient not found.")
            demographics = self.cipher.decrypt_json(patient["encrypted_demographics"], f"patient:{study_id}")
            rows = conn.execute(
                "SELECT * FROM visits WHERE study_id = ? ORDER BY visit_date, visit_id", (study_id,),
            ).fetchall()
            visits = []
            for row in rows:
                visit = dict(row)
                visit.update(self.cipher.decrypt_json(visit.pop("encrypted_payload"), _visit_aad(row)))
                visits.append(visit)
            self._append_audit(conn, actor["username"], actor["role"], "PATIENT_READ", "patient", study_id)
        baseline = visits[0]["lsa_total"] if visits else None
        latest = visits[-1]["lsa_total"] if visits else None
        return {
            "study_id": study_id, "enrollment_date": patient["enrollment_date"], "demographics": demographics,
            "n_visits": len(visits), "baseline_lsa": baseline, "latest_lsa": latest,
            "net_change": round(latest - baseline, 2) if visits else None,
            "overall_alert_level": max((v["alert_level"] for v in visits), default="neutral", key=_ALERT_PRIORITY.get),
            "visits": visits,
        }

    def list_patients(self, actor: dict, limit: int = 100) -> list[dict]:
        with self._transaction(write=True) as conn:
            rows = conn.execute(
                """SELECT p.study_id, p.enrollment_date,
                    (SELECT COUNT(*) FROM visits WHERE study_id = p.study_id) AS visit_count,
                    v.visit_date AS latest_visit_date, v.lsa_total AS latest_lsa, v.lsa_restricted,
                    v.predicted_risk AS latest_risk, v.risk_tier, v.alert_level AS latest_alert_level
                FROM patients p LEFT JOIN visits v ON v.visit_id = (
                    SELECT visit_id FROM visits WHERE study_id = p.study_id ORDER BY visit_date DESC, visit_id DESC LIMIT 1
                ) ORDER BY v.visit_date DESC, p.study_id LIMIT ?""", (max(0, limit),),
            ).fetchall()
            self._append_audit(conn, actor["username"], actor["role"], "PATIENT_LIST", "patient", "")
            return [dict(row) for row in rows]

    def export_deidentified_cohort_df(
        self, actor: dict, latest_only: bool = True, include_synthetic: bool = False,
    ) -> pd.DataFrame:
        """Export allowlisted columns and find each patient's latest eligible visit."""
        columns = ["patient_id", *DEFAULT_PREDICTORS, "education", "lsa_total", "lsa_restricted", "synthetic_demo"]
        records: dict[str, list[dict]] = {}
        n_rows = 0
        with self._transaction(write=True) as conn:
            rows = conn.execute("SELECT * FROM visits ORDER BY study_id, visit_date DESC, visit_id DESC")
            for row in rows:
                study_id = row["study_id"]
                if latest_only and study_id in records:
                    continue
                visit = self.cipher.decrypt_json(row["encrypted_payload"], _visit_aad(row))
                synthetic_demo = bool(row["is_demo"] or visit["record"].get("synthetic_demo", False))
                if synthetic_demo and not include_synthetic:
                    continue
                scored = visit["scored"]
                education = scored.get("education_stratum", scored.get("education"))
                education = education if isinstance(education, str) and education in _EDUCATION_CODES else None
                records.setdefault(study_id, []).append({
                    **_patient_to_model_features(scored),
                    "education_code": _EDUCATION_CODES.get(education), "education": education,
                    "lsa_total": row["lsa_total"], "lsa_restricted": row["lsa_restricted"],
                    "synthetic_demo": int(synthetic_demo),
                })
                n_rows += 1
            self._append_audit(
                conn, actor["username"], actor["role"], "COHORT_EXPORT", "cohort", "",
                details={"latest_only": latest_only, "include_synthetic": include_synthetic, "n_rows": n_rows},
            )
        return pd.DataFrame([
            {"patient_id": f"COHORT-{index:04d}", **record}
            for index, visits in enumerate(records.values(), start=1)
            for record in reversed(visits)
        ], columns=columns)

    def submit_feedback(self, category: str, rating: int, screen_context: str, comment_text: str, actor: dict) -> dict:
        validate_no_pii({"comment_text": comment_text, "category": category, "screen_context": screen_context})
        if not all(isinstance(field, str) for field in (category, screen_context, comment_text)):
            raise ValueError("Feedback fields must be text.")
        if type(rating) is not int or not 1 <= rating <= 5:
            raise ValueError("Feedback rating must be an integer from 1 to 5.")
        with self._transaction(write=True) as conn:
            cursor = conn.execute(
                """INSERT INTO clinical_feedback (created_at, actor_username, actor_role, category, rating,
                    screen_context, comment_text) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (_now(), actor["username"], actor["role"], category, rating, screen_context, comment_text),
            )
            feedback_id = cursor.lastrowid
            self._append_audit(conn, actor["username"], actor["role"], "FEEDBACK_SUBMIT", "feedback", str(feedback_id))
            return dict(conn.execute("SELECT * FROM clinical_feedback WHERE feedback_id = ?", (feedback_id,)).fetchone())

    def list_feedback(self, actor: dict, limit: int = 100) -> list[dict]:
        with self._transaction() as conn:
            return [dict(row) for row in conn.execute(
                "SELECT * FROM clinical_feedback ORDER BY feedback_id DESC LIMIT ?", (max(0, limit),),
            )]

    def list_audit_log(self, limit: int = 100) -> list[dict]:
        with self._transaction() as conn:
            return [dict(row) for row in conn.execute(
                "SELECT * FROM audit_log ORDER BY seq DESC LIMIT ?", (max(0, limit),),
            )]

    def seed_demo_longitudinal_patients(self, actor: dict, *, model_bundle: dict | None = None) -> None:
        """Atomically seed three clearly synthetic patient histories in an empty repository."""
        with self._transaction(write=True) as conn:
            if conn.execute("SELECT 1 FROM patients LIMIT 1").fetchone() is not None:
                return
            model = _fit_demo_model() if model_bundle is None else model_bundle
            cases = (
                ({"age": 76, "sex": "female", "housing": "stairs", "nihss": 6, "mmse": 22,
                  "education": "primary", "assistive_device": True, "fall_history_1yr": True},
                 [(66, 80, 17, 5, 7.5, 31), (58, 75, 19, 6, 6.5, 28), (46, 65, 23, 8, 5.5, 23)]),
                ({"age": 68, "sex": "male", "nihss": 4, "mmse": 26},
                 [(38, 55, 24, 7, 5.0, 24), (50, 65, 20, 5, 6.5, 32), (64, 80, 16, 3, 8.0, 40)]),
                ({"age": 65, "sex": "female", "nihss": 2, "mmse": 28},
                 [(78, 90, 12, 2, 8.5, 45), (82, 95, 11, 2, 9.0, 46)]),
            )
            for index, (demographics, trajectory) in enumerate(cases, start=1):
                study_id = f"IMMU-2026-{index:03d}"
                for month, (lsa, bi, tug, gds, mfes, ssrs) in enumerate(trajectory, start=1):
                    record = {
                        **demographics, "patient_id": study_id, "lsa_total": lsa, "bi": bi, "tug": tug,
                        "gds15": gds, "mfes": [mfes] * 14, "ssrs": ssrs, "synthetic_demo": True,
                    }
                    scored = score_patient_record(record)
                    profile = build_webber_profile(scored)
                    risk = predict_individual_risk(_patient_to_model_features(scored), model)
                    label = "Synthetic baseline" if month == 1 else "Synthetic follow-up"
                    self._save_assessment(conn, study_id, f"2026-{month:02d}-15", label, record, scored, profile, risk, actor)

"""Offline-first 3-tab bilingual clinical workbench (zero cloud dependency, stdlib http.server)."""
from __future__ import annotations
import io
import ipaddress
import json
import math
import os
import socket
from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs, unquote, urlsplit
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, Optional
import pandas as pd
from cryptography.exceptions import InvalidTag

from .scoring_lsa import evaluate_lsa_change
from .scoring_scales import score_patient_record, score_cohort_dataframe
from .clinical_profile import build_webber_profile, generate_nursing_foci, normalize_language, render_clinical_report_html
from .prediction_model import (
    DEFAULT_PREDICTORS as _DEFAULT_PREDICTORS, _fit_demo_model, benchmark_prediction_models,
    fit_and_validate_model, predict_individual_risk, recalibrate_model_bundle, simulate_rehab_interventions,
)
from .security_auth import (
    AuthError, PermissionDeniedError, PIIDetectedError, ROLE_PERMISSIONS, SessionManager,
    read_screened_csv, validate_no_pii, validate_study_id,
)
from .storage_db import DEMO_USERNAMES, ClinicalRepository, _patient_to_model_features
from .synthetic_cohort import generate_demo_cohort

MAX_REQUEST_BODY_BYTES = 10 * 1024 * 1024
DEFAULT_PREDICTORS = list(_DEFAULT_PREDICTORS)

TEMPLATE_CSV = (
    "patient_id,enrollment_date,age,sex_male,education,education_code,housing_stairs,residence_rural,"
    "monthly_income,assistive_device,stroke_hemorrhagic,stroke_duration_months,nihss,comorbidity_count,"
    "fall_history_1yr,bmi,bi,tug,mmse,gds15,mfes,ssrs,lsa_total\n"
    "SAMPLE-001,2025-10-15,72,1,primary,1,1,0,2200,1,0,18,6,3,1,24.5,75,17.5,19,7,6.4,21,32.0\n"
    "SAMPLE-002,2025-11-02,66,0,secondary_plus,2,0,0,5200,0,0,24,2,1,0,23.1,95,11.2,27,2,9.1,44,84.0\n"
)

def _validate_model_bundle(bundle: Dict[str, Any]) -> None:
    features = bundle.get("selected_features")
    if not isinstance(features, list) or not features or not all(isinstance(f, str) and f for f in features):
        raise ValueError("Model bundle requires a nonempty list of feature names.")
    if len(set(features)) != len(features):
        raise ValueError("Model bundle feature names must be unique.")
    coefs = _object(bundle.get("coefficients_raw"))
    medians = _object(bundle.get("train_medians"))
    if not all(f in coefs and f in medians for f in features):
        raise ValueError("Model bundle requires a coefficient and training median for every feature.")
    values = [bundle.get("intercept_raw"), *(coefs[f] for f in features), *(medians[f] for f in features)]
    if not all(type(value) in (float, int) and math.isfinite(value) for value in values):
        raise ValueError("Model bundle coefficients, intercept and medians must be finite numbers.")


from .ui_nurse_workbench import INDEX_HTML, PWA_MANIFEST_JSON

def _handle_legacy(path: str, payload: Dict[str, Any], state: Optional[AppState]) -> tuple[int, bytes, str]:
    """Pure-Python request dispatcher for local HTTP workbench and deterministic testing."""
    if path == "/api/health":
        return _json_response({"status": "ok", "offline": True, "demo_mode": bool(state and state.demo_mode)})
    if path == "/api/template":
        return 200, TEMPLATE_CSV.encode("utf-8"), "text/csv; charset=utf-8"
    if path in {"/api/evaluate", "/api/report"}:
        validate_no_pii(payload)
    if path == "/api/evaluate":
        lang = normalize_language(payload.get("lang", "zh"))
        scored = score_patient_record(payload["record"])
        profile = build_webber_profile(scored)
        foci = generate_nursing_foci(profile, lang=lang)
        risk = predict_individual_risk(_patient_to_model_features(scored), get_active_model(state))
        longitudinal = None
        if payload.get("baseline_lsa") is not None and scored.get("lsa_total") is not None:
            longitudinal = evaluate_lsa_change(float(payload["baseline_lsa"]), float(scored["lsa_total"]))
        body = json.dumps({"profile": profile, "foci": foci, "risk": risk, "longitudinal": longitudinal}, ensure_ascii=False).encode("utf-8")
        return 200, body, "application/json; charset=utf-8"
    if path == "/api/report":
        lang = normalize_language(payload.get("lang", "zh"))
        scored = score_patient_record(payload["record"])
        profile = build_webber_profile(scored)
        risk = predict_individual_risk(_patient_to_model_features(scored), get_active_model(state))
        html = render_clinical_report_html(profile, risk_prediction=risk, lang=lang)
        return 200, html.encode("utf-8"), "text/html; charset=utf-8"
    if path == "/api/batch-score":
        validate_no_pii({**payload, "csv_text": None})
        df = _analytics_cohort(payload)
        res = score_cohort_dataframe(df, lsa_cutoff=60.0, inclusive_cutoff=bool(payload.get("inclusive_cutoff", True)))
        scored_df = res["data"]
        cols = [c for c in ["patient_id", "lsa_total", "lsa_restricted", "tug_impaired", "cognitive_impairment", "fear_of_falling"] if c in scored_df.columns]
        preview_df = scored_df[cols].head(10).astype(object)
        preview = preview_df.where(preview_df.notna(), "NA").to_dict(orient="records")
        body = json.dumps({"qc": res["qc"], "preview": preview, "scored_csv": scored_df.to_csv(index=False)}, ensure_ascii=False).encode("utf-8")
        return 200, body, "application/json; charset=utf-8"
    return _json_response({"error": "unknown endpoint"}, 404)


class AppState:
    """Repository, bearer sessions and models scoped to one workbench."""

    def __init__(
        self, repo: Optional[ClinicalRepository] = None, sessions: Optional[SessionManager] = None,
        active_model: Optional[Dict[str, Any]] = None, *, db_path: str | Path | None = None,
        demo_mode: bool | None = None,
    ):
        if repo is not None and db_path is not None:
            raise ValueError("Supply either a repository or a database path.")
        self.demo_mode = os.environ.get("LIFESPACE_DEMO_MODE") == "1" if demo_mode is None else demo_mode
        default_filename = "demo.db" if self.demo_mode else "clinical.db"
        location = db_path if db_path is not None else (
            os.environ.get("LIFESPACE_DB_PATH") or Path.home() / ".lifespacestroke" / default_filename
        )
        self.repo = repo if repo is not None else ClinicalRepository(location, demo_mode=self.demo_mode)
        self.sessions = sessions if sessions is not None else SessionManager()
        self.active_model = _fit_demo_model() if active_model is None else active_model
        self._model_lock = Lock()
        if self.demo_mode:
            if repo is not None and not repo.demo_mode:
                self.repo.seed_demo_accounts()
            self.repo.seed_demo_longitudinal_patients(
                {"username": "system", "role": "admin"}, model_bundle=self.active_model,
            )


_DEFAULT_STATE: Optional[AppState] = None
_STATE_LOCK = Lock()
_LEGACY_METHODS = {
    "/api/health": {"GET", "POST"}, "/api/template": {"GET", "POST"},
    "/api/evaluate": {"POST"}, "/api/report": {"POST"},
    "/api/batch-score": {"POST"},
}
_ROUTES = {
    ("POST", "/api/auth/login"): (),
    ("POST", "/api/auth/logout"): (),
    ("GET", "/api/auth/me"): (),
    ("POST", "/api/patients/save"): ("patient:write",),
    ("GET", "/api/patients"): ("patient:read",),
    ("GET", "/api/patients/trajectory"): ("patient:read",),
    ("POST", "/api/train"): ("model:train",),
    ("POST", "/api/load-model"): ("model:load",),
    ("GET", "/api/export-model"): ("model:export",),
    ("POST", "/api/export-model"): ("model:export",),
    ("POST", "/api/model/benchmark"): ("model:benchmark",),
    ("POST", "/api/model/recalibrate"): ("model:recalibrate",),
    ("GET", "/api/audit/logs"): ("audit:read", "audit:verify"),
    ("GET", "/api/audit/verify"): ("audit:verify",),
    ("POST", "/api/feedback"): ("feedback:write",),
    ("GET", "/api/feedback"): ("feedback:read", "feedback:write"),
    ("GET", "/api/cohort/export-db"): ("cohort:export_deid",),
}


def _default_state() -> AppState:
    global _DEFAULT_STATE
    with _STATE_LOCK:
        if _DEFAULT_STATE is None:
            _DEFAULT_STATE = AppState()
        return _DEFAULT_STATE


def get_active_model(state: Optional[AppState] = None) -> Dict[str, Any]:
    """Snapshot the active bundle, which model updates replace as a unit."""
    state = state if state is not None else _default_state()
    with state._model_lock:
        return state.active_model


def _json_response(body: Any, code: int = 200) -> tuple[int, bytes, str]:
    return code, json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8"), "application/json; charset=utf-8"


def _bearer_token(headers: Optional[Mapping[str, str]]) -> str:
    header = next((value for key, value in (headers or {}).items() if key.lower() == "authorization"), "")
    scheme, _, token = header.strip().partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise AuthError("Bearer authentication required.")
    return token.strip()


def _object(value: Any) -> dict:
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object.")
    return value


def _boolean(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.lower() in {"true", "false"}:
        return value.lower() == "true"
    raise ValueError("Expected true or false.")


def _read_screened_csv(csv_text: str) -> pd.DataFrame:
    return read_screened_csv(io.StringIO(csv_text))


def _analytics_cohort(payload: dict, *, recalibration: bool = False) -> pd.DataFrame:
    csv_text = payload.get("csv_text", "")
    if not isinstance(csv_text, str):
        raise ValueError("csv_text must be text.")
    if csv_text.strip():
        return _read_screened_csv(csv_text)
    if recalibration:
        df = generate_demo_cohort(n=450, seed=2027)
        df["lsa_total"] = (df["lsa_total"] + 12.0).clip(0.0, 120.0)
        df["lsa_restricted"] = (df["lsa_total"] <= 60.0).astype(int)
        return df
    return generate_demo_cohort(n=450, seed=2026)


def _handle_stateful(
    route: tuple[str, str], payload: dict, headers: Optional[Mapping[str, str]],
    state: AppState, study_id: Optional[str],
) -> tuple[int, bytes, str]:
    method, path = route
    repo, sessions = state.repo, state.sessions
    if path == "/api/auth/login":
        username, password = payload.get("username"), payload.get("password")
        if not isinstance(username, str) or not isinstance(password, str):
            raise ValueError("Username and password are required.")
        if not state.demo_mode and username in DEMO_USERNAMES:
            raise AuthError("Invalid username or password.")
        user = repo.authenticate(username, password)
        if user is None:
            raise AuthError("Invalid username or password.")
        return _json_response({"token": sessions.create_session(user), "user": user})

    token = _bearer_token(headers)
    actor = sessions.validate_session(token)
    permissions = ROLE_PERMISSIONS.get(actor["role"], ())
    required = _ROUTES[route]
    if required and not any(permission in permissions for permission in required):
        raise PermissionDeniedError("Permission denied.")
    if path == "/api/auth/logout":
        sessions.revoke_session(token)
        repo.append_audit(actor["username"], actor["role"], "LOGOUT", "user", str(actor["user_id"]))
        return _json_response({"status": "ok"})
    if path == "/api/auth/me":
        return _json_response({"user": actor, "permissions": sorted(permissions)})

    if path == "/api/patients/save":
        study_id = validate_study_id(payload.get("study_id"))
        record = _object(payload.get("record"))
        validate_no_pii(record)
        record = {**record, "patient_id": study_id}
        scored = score_patient_record(record)
        if "lsa_total" not in scored:
            raise ValueError("A scored LSA total is required.")
        risk = predict_individual_risk(_patient_to_model_features(scored), get_active_model(state))
        return _json_response(repo.save_assessment(
            study_id, payload.get("visit_date"), payload.get("visit_label", "Follow-up"),
            record, scored, build_webber_profile(scored), risk, actor, is_demo=state.demo_mode,
        ))
    if path == "/api/patients":
        return _json_response({"patients": repo.list_patients(actor, int(payload.get("limit", 100)))})
    if path == "/api/patients/trajectory":
        try:
            return _json_response(repo.get_patient_trajectory(study_id, actor))
        except KeyError as exc:
            if exc.args == ("Patient not found.",):
                return _json_response({"error": "Patient not found."}, 404)
            raise
    if path in {"/api/train", "/api/load-model"}:
        if path == "/api/train":
            validate_no_pii({**payload, "csv_text": None})
            df = _analytics_cohort(payload)
            uploaded = bool(payload.get("csv_text", "").strip())
            if uploaded:
                df = score_cohort_dataframe(df)["data"]
            bundle = fit_and_validate_model(
                df, "lsa_restricted", DEFAULT_PREDICTORS,
                split_mode=payload.get("split_mode", "temporal"), n_bootstrap=80,
                model_name="Uploaded Clinical Cohort Model" if uploaded else "Synthetic Benchmark Cohort Model (450 cases)",
            )["model_bundle"]
            action = "MODEL_TRAIN"
        else:
            validate_no_pii(payload)
            bundle = deepcopy(payload)
            action = "MODEL_LOAD"
        _validate_model_bundle(bundle)
        response = _json_response({"model_bundle": bundle})
        with state._model_lock:
            repo.append_audit(actor["username"], actor["role"], action, "model", "")
            state.active_model = bundle
        return response
    if path == "/api/export-model":
        bundle = get_active_model(state)
        repo.append_audit(actor["username"], actor["role"], "MODEL_EXPORT", "model", "")
        return _json_response(bundle)
    if path == "/api/model/benchmark":
        df = _analytics_cohort(payload)
        options = {k: payload[k] for k in (
            "outcome_col", "predictors", "baseline_predictors", "outer_splits", "inner_splits",
            "n_bootstrap", "random_state",
        ) if k in payload}
        result = benchmark_prediction_models(df, **options)
        repo.append_audit(actor["username"], actor["role"], "MODEL_BENCHMARK", "model", "")
        return _json_response(result)
    if path == "/api/model/recalibrate":
        apply = _boolean(payload.get("apply_to_active", False))
        current = get_active_model(state)
        result = recalibrate_model_bundle(
            current, _analytics_cohort(payload, recalibration=True),
            outcome_col=payload.get("outcome_col", "lsa_restricted"),
            method=payload.get("method", "logistic_recalibration"),
        )
        with state._model_lock:
            if apply and state.active_model is not current:
                raise ValueError("Active model changed during recalibration. Retry with the current model.")
            repo.append_audit(
                actor["username"], actor["role"], "MODEL_RECALIBRATE", "model", "",
                details={"applied": apply, "method": result["recalibration_params"]["method"]},
            )
            if apply:
                state.active_model = deepcopy(result["updated_bundle"])
        return _json_response({**result, "applied_to_active": apply})
    if path == "/api/audit/logs":
        return _json_response({"logs": repo.list_audit_log(int(payload.get("limit", 100)))})
    if path == "/api/audit/verify":
        return _json_response(repo.verify_audit_chain())
    if path == "/api/feedback" and method == "POST":
        return _json_response(repo.submit_feedback(
            payload.get("category"), payload.get("rating"), payload.get("screen_context"),
            payload.get("comment_text"), actor,
        ))
    if path == "/api/feedback":
        return _json_response({"feedback": repo.list_feedback(actor, int(payload.get("limit", 100)))})
    if path == "/api/cohort/export-db":
        df = repo.export_deidentified_cohort_df(
            actor, _boolean(payload.get("latest_only", True)), _boolean(payload.get("include_synthetic", False)),
        )
        return 200, df.to_csv(index=False).encode("utf-8"), "text/csv; charset=utf-8"
    return _json_response({"error": "unknown endpoint"}, 404)


def handle_api_request(
    path: str, payload: Dict[str, Any], headers: Optional[Mapping[str, str]] = None,
    method: str = "POST", state: Optional[AppState] = None,
) -> tuple[int, bytes, str]:
    """Dispatch legacy and authenticated requests with shared HTTP response semantics."""
    try:
        url = urlsplit(path)
        path, method = url.path, method.upper()
        payload = _object(payload)
        if method == "GET":
            payload = {**payload, **{key: value[-1] for key, value in parse_qs(url.query).items()}}
        has_auth = any(key.lower() == "authorization" for key in (headers or {}))
        if method in _LEGACY_METHODS.get(path, ()):
            return _handle_legacy(path, payload, state)
        if method == "POST" and path == "/api/simulate":
            if has_auth:
                state = state if state is not None else _default_state()
                state.sessions.require_permission(_bearer_token(headers), "simulate:run")
            if "record" in payload:
                record = _object(payload["record"])
                validate_no_pii(record)
                features = _patient_to_model_features(score_patient_record(record))
            else:
                features = _object(payload.get("patient_features", payload.get("features")))
                validate_no_pii(features)
            modifications = payload.get("custom_modifications")
            if modifications is not None:
                validate_no_pii(_object(modifications))
            return _json_response(simulate_rehab_interventions(features, get_active_model(state), modifications))

        study_id = None
        segments = path.split("/")
        if len(segments) == 5 and segments[1:3] == ["api", "patients"] and segments[4] == "trajectory":
            study_id = unquote(segments[3])
            path = "/api/patients/trajectory"
        route = (method, path)
        if route not in _ROUTES or (path == "/api/patients/trajectory" and study_id is None):
            return _json_response({"error": "unknown endpoint"}, 404)
        if path != "/api/auth/login":
            _bearer_token(headers)
        return _handle_stateful(route, payload, headers, state if state is not None else _default_state(), study_id)
    except PIIDetectedError as exc:
        return _json_response({"error": str(exc), "pii_blocked": True, "violations": exc.violations}, 400)
    except PermissionDeniedError as exc:
        return _json_response({"error": str(exc)}, 403)
    except AuthError as exc:
        return _json_response({"error": str(exc)}, 401)
    except (TypeError, ValueError, KeyError, OverflowError) as exc:
        message = str(exc)
        try:
            validate_no_pii(message)
        except PIIDetectedError:
            message = "Invalid request data."
        return _json_response({"error": message}, 400)
    except InvalidTag:
        return _json_response({"error": "Stored record failed integrity verification."}, 500)


def make_handler(state: Optional[AppState] = None):
    downloads = {
        "/api/template": "lifespacestroke_cohort_template.csv",
        "/api/export-model": "lifespacestroke_model_bundle.json",
        "/api/cohort/export-db": "lifespacestroke_deidentified_cohort.csv",
    }

    class Handler(BaseHTTPRequestHandler):
        timeout = 30

        def log_message(self, format, *args):
            return

        def _send(self, code: int, body: bytes, content_type: str, download_name: Optional[str] = None):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            if urlsplit(self.path).path.startswith("/api/"):
                self.send_header("Cache-Control", "no-store")
            if code == 401:
                self.send_header("WWW-Authenticate", "Bearer")
            if download_name:
                self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path in ("/", "/index.html"):
                self._send(200, INDEX_HTML.encode("utf-8"), "text/html; charset=utf-8")
                return
            if path == "/manifest.json":
                self._send(200, PWA_MANIFEST_JSON.encode("utf-8"), "application/manifest+json; charset=utf-8")
                return
            code, body, content_type = handle_api_request(self.path, {}, self.headers, "GET", state)
            self._send(code, body, content_type, downloads.get(path) if code == 200 else None)

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length > MAX_REQUEST_BODY_BYTES:
                    self._send(*_json_response({"error": "Request body too large."}, 413))
                    return
                if length < 0:
                    raise ValueError("Negative content length.")
                payload = json.loads(self.rfile.read(length)) if length else {}
            except (ValueError, OverflowError):
                self._send(*_json_response({"error": "Invalid JSON request body."}, 400))
                return
            self._send(*handle_api_request(self.path, payload, self.headers, "POST", state))

    return Handler


def run_server(
    host: str = "127.0.0.1", port: int = 8765, db_path: str | Path | None = None,
    demo_mode: bool | None = None, allow_non_loopback: bool = False,
):
    if host.casefold() == "localhost":
        host = "127.0.0.1"
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = False
    if not loopback and not allow_non_loopback:
        raise ValueError("Refusing to bind non-loopback address without allow_non_loopback=True (HTTP has no TLS).")

    class IPv6HTTPServer(HTTPServer):
        address_family = socket.AF_INET6

    state = AppState(db_path=db_path, demo_mode=demo_mode)
    server_type = IPv6HTTPServer if ":" in host else HTTPServer
    server = server_type((host, port), make_handler(state))
    url_host = f"[{host}]" if ":" in host else host
    print(f"LifeSpace-Stroke offline clinical workbench running at http://{url_host}:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def main():
    run_server()


if __name__ == "__main__":
    main()

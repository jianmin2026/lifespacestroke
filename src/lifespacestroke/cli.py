"""Research-grade CLI for lifespacestroke (batch QC, nested CV benchmark, Steyerberg recalibration,
What-If simulation, audit-chain verification, de-identified export, and offline Pad app server)."""
from __future__ import annotations
import argparse
import getpass
import json
import os
import sqlite3
import sys
from pathlib import Path
import pandas as pd

from .synthetic_cohort import generate_demo_cohort
from .scoring_scales import score_cohort_dataframe
from .prediction_model import (
    DEFAULT_PREDICTORS as _DEFAULT_PREDICTORS,
    fit_and_validate_model,
    save_model_bundle,
    load_model_bundle,
    plot_validation_panel,
    build_univariate_table,
    benchmark_prediction_models,
    recalibrate_model_bundle,
    evaluate_input_scenarios,
)
from .security_auth import PIIDetectedError, read_screened_csv, validate_no_pii
from .storage_db import ClinicalRepository
from .webapp import run_server

DEFAULT_PREDICTORS = list(_DEFAULT_PREDICTORS)


def _load_or_demo_cohort(input_csv: str | None, *, shifted: bool = False) -> pd.DataFrame:
    if input_csv:
        return read_screened_csv(Path(input_csv))
    df = generate_demo_cohort(n=450, seed=2027 if shifted else 2026)
    if shifted:
        df["lsa_total"] = (df["lsa_total"] + 12.0).clip(0.0, 120.0)
        df["lsa_restricted"] = (df["lsa_total"] <= 60.0).astype(int)
    return df


def main(argv=None):
    try:
        _run(argv)
    except PIIDetectedError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        raise SystemExit(1) from None


def _run(argv):
    parser = argparse.ArgumentParser(
        prog="lifespacestroke",
        description="Post-stroke life-space clinical assessment, encrypted tracking, and prediction toolkit",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_app = sub.add_parser("app", help="Launch offline iPad/tablet bedside rounding PWA app")
    p_app.add_argument("--host", default="127.0.0.1")
    p_app.add_argument("--port", type=int, default=8765)
    p_app.add_argument("--db", default=None, help="Path to encrypted SQLite database")
    p_app.add_argument("--demo", action="store_true", default=None, help="Seed synthetic demo accounts and visits")
    p_app.add_argument("--allow-non-loopback", action="store_true", help="Permit HTTP binding outside loopback")

    p_admin = sub.add_parser("init-admin", help="Create the first administrator in an empty clinical database")
    p_admin.add_argument("--db", required=True)
    p_admin.add_argument("--username", required=True)
    p_admin.add_argument("--department", default="")

    p_demo = sub.add_parser("demo", help="Run reproducible benchmark pipeline and save outputs")
    p_demo.add_argument("--outdir", default="./lifespacestroke_demo_out")
    p_demo.add_argument("--split", choices=["temporal", "stratified"], default="temporal")

    p_batch = sub.add_parser("batch-score", help="Batch-score a clinical cohort CSV and export QC summary")
    p_batch.add_argument("input_csv")
    p_batch.add_argument("--out", default="scored_cohort.csv")
    p_batch.add_argument("--cutoff", type=float, default=60.0)
    p_batch.add_argument("--strict-lt", action="store_true", help="Use LSA < cutoff instead of LSA <= cutoff")

    p_bench = sub.add_parser("benchmark", help="Run leakage-controlled nested CV 4-model benchmark (ΔAUC, NRI, IDI)")
    p_bench.add_argument("--input", default=None, help="Optional cohort CSV (defaults to 450-case synthetic cohort)")
    p_bench.add_argument("--outer-splits", type=int, default=5)
    p_bench.add_argument("--inner-splits", type=int, default=3)
    p_bench.add_argument("--n-bootstrap", type=int, default=100)
    p_bench.add_argument("--out-dir", default="./benchmark_out")

    p_recal = sub.add_parser("recalibrate", help="Recalibrate on a supplied cohort (defaults to a shifted synthetic cohort)")
    p_recal.add_argument("--model", default=None, help="Existing model bundle JSON (fits demo bundle if omitted)")
    p_recal.add_argument("--external", default=None, help="Recalibration cohort CSV (uses shifted synthetic cohort if omitted)")
    p_recal.add_argument("--validation", help="Held-out evaluation cohort CSV")
    p_recal.add_argument("--method", choices=["logistic_recalibration", "intercept_only"], default="logistic_recalibration")
    p_recal.add_argument("--out-model", default="recalibrated_model_bundle.json")

    p_sim = sub.add_parser("simulate", help="Evaluate modeled risk sensitivity to altered inputs")
    p_sim.add_argument("--model", default=None, help="Model bundle JSON (fits demo bundle if omitted)")
    p_sim.add_argument("--patient-json", default=None, help="JSON file containing baseline patient features")
    p_sim.add_argument("--tug", type=float, default=None, help="Custom target TUG seconds")
    p_sim.add_argument("--mfes", type=float, default=None, help="Custom target MFES mean")
    p_sim.add_argument("--gds15", type=float, default=None, help="Custom target GDS-15 score")
    p_sim.add_argument("--ssrs", type=float, default=None, help="Custom target SSRS score")

    p_audit = sub.add_parser("verify-audit", help="Run SHA-256 hash-chained audit verification in SQLite")
    p_audit.add_argument("--db", required=True, help="Path to encrypted SQLite database")

    p_exp = sub.add_parser("export-db", help="Export de-identified research cohort CSV from encrypted SQLite DB")
    p_exp.add_argument("--db", required=True, help="Path to encrypted SQLite database")
    p_exp.add_argument("--username", required=True, help="Researcher or admin username")
    p_exp.add_argument("--out", default="deidentified_cohort.csv")
    p_exp.add_argument("--all-visits", action="store_true", help="Export all visits instead of latest visit per patient")

    p_exp.add_argument("--include-synthetic", action="store_true", help="Include labeled synthetic demo visits")

    for command in (p_admin, p_exp):
        passwords = command.add_mutually_exclusive_group()
        passwords.add_argument("--password", default=None)
        passwords.add_argument("--password-stdin", action="store_true")
    args = parser.parse_args(argv)
    if args.cmd in ("init-admin", "export-db") and args.password is None:
        args.password = sys.stdin.readline().rstrip("\r\n") if args.password_stdin else getpass.getpass()


    if args.cmd == "app":
        try:
            run_server(
                host=args.host, port=args.port, db_path=args.db,
                demo_mode=args.demo, allow_non_loopback=args.allow_non_loopback,
            )
        except ValueError as exc:
            p_app.error(str(exc))
    elif args.cmd == "init-admin":
        try:
            user = ClinicalRepository(args.db).bootstrap_admin(args.username, args.password, args.department)
        except ValueError as exc:
            p_admin.error(str(exc))
        print(json.dumps(user, ensure_ascii=False))
    elif args.cmd == "demo":
        outdir = Path(args.outdir)
        outdir.mkdir(parents=True, exist_ok=True)
        df = generate_demo_cohort(n=450, seed=2026)
        df.to_csv(outdir / "synthetic_stroke_lsa_cohort.csv", index=False)
        uni = build_univariate_table(df, "lsa_restricted", DEFAULT_PREDICTORS)
        uni.to_csv(outdir / "univariate_table.csv", index=False)
        res = fit_and_validate_model(df, "lsa_restricted", DEFAULT_PREDICTORS, split_mode=args.split)
        save_model_bundle(res["model_bundle"], outdir / "trained_model_bundle.json")
        plot_validation_panel(res, outdir / "validation_panel.png")
        print(json.dumps(res["model_bundle"]["validation_metrics"], indent=2))
    elif args.cmd == "batch-score":
        df = read_screened_csv(Path(args.input_csv))
        res = score_cohort_dataframe(df, lsa_cutoff=args.cutoff, inclusive_cutoff=not args.strict_lt)
        res["data"].to_csv(args.out, index=False)
        print(json.dumps(res["qc"], indent=2, ensure_ascii=False))
    elif args.cmd == "benchmark":
        outdir = Path(args.out_dir)
        df = _load_or_demo_cohort(args.input)
        outdir.mkdir(parents=True, exist_ok=True)
        res = benchmark_prediction_models(
            df,
            outcome_col="lsa_restricted",
            predictors=DEFAULT_PREDICTORS,
            outer_splits=args.outer_splits,
            inner_splits=args.inner_splits,
            n_bootstrap=args.n_bootstrap,
        )
        summary_rows = [{k: v for k, v in m.items() if k != "oof_prob"} for m in res["models"]]
        pd.DataFrame(summary_rows).to_csv(outdir / "nested_cv_benchmark.csv", index=False)
        (outdir / "nested_cv_benchmark.json").write_text(
            json.dumps({**res, "models": summary_rows}, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(json.dumps({
            "n_samples": res["n_samples"],
            "n_events": res["n_events"],
            "recommended_model": res["recommended_model"],
            "models": summary_rows,
        }, indent=2, ensure_ascii=False))
    elif args.cmd == "recalibrate":
        ext_df = _load_or_demo_cohort(args.external, shifted=True)
        validation = read_screened_csv(Path(args.validation)) if args.validation else None
        if args.model:
            bundle = load_model_bundle(args.model)
        else:
            df_dev = generate_demo_cohort(n=450, seed=2026)
            bundle = fit_and_validate_model(df_dev, "lsa_restricted", DEFAULT_PREDICTORS, n_bootstrap=40)["model_bundle"]
        res = recalibrate_model_bundle(bundle, ext_df, method=args.method, validation_df=validation)
        save_model_bundle(res["updated_bundle"], args.out_model)
        summary = {
            "recalibration_params": res["recalibration_params"],
            "before_metrics": res["before_metrics"],
            "after_metrics": res["after_metrics"],
            "saved_model": str(Path(args.out_model).resolve()),
        }
        if validation is not None:
            for key in ("heldout_before_metrics", "heldout_after_metrics"):
                summary[key] = res[key]
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    elif args.cmd == "simulate":
        if args.patient_json:
            patient = json.loads(Path(args.patient_json).read_text(encoding="utf-8"))
            validate_no_pii(patient)
        else:
            patient = {
                "age": 72, "sex_male": 1, "education_code": 1, "housing_stairs": 1,
                "residence_rural": 0, "monthly_income": 2200, "assistive_device": 1,
                "stroke_hemorrhagic": 0, "stroke_duration_months": 18, "nihss": 6,
                "comorbidity_count": 3, "fall_history_1yr": 1, "bmi": 24.5,
                "bi": 75, "tug": 17.5, "mmse": 19, "gds15": 7, "mfes": 7.3, "ssrs": 21,
            }
        if args.model:
            bundle = load_model_bundle(args.model)
        else:
            df_dev = generate_demo_cohort(n=450, seed=2026)
            bundle = fit_and_validate_model(df_dev, "lsa_restricted", DEFAULT_PREDICTORS, n_bootstrap=40)["model_bundle"]
        custom = {k: v for k, v in {
            "tug": args.tug, "mfes": args.mfes, "gds15": args.gds15, "ssrs": args.ssrs,
        }.items() if v is not None}
        res = evaluate_input_scenarios(patient, bundle, custom or None)
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "verify-audit":
        args.db = os.path.expanduser(args.db)
        if not os.path.isfile(args.db):
            p_audit.error(f"Database file not found: {args.db}")
        try:
            status = ClinicalRepository.verify_audit_file(args.db)
        except (OSError, sqlite3.Error) as exc:
            p_audit.error(f"Cannot verify audit database: {exc}")
        print(json.dumps(status, indent=2, ensure_ascii=False))
        if not status["valid"]:
            sys.exit(1)
    elif args.cmd == "export-db":
        repo = ClinicalRepository(args.db)
        user = repo.authenticate(args.username, args.password)
        if not user or user["role"] not in {"researcher", "admin"}:
            print(json.dumps({"error": "Authentication failed or researcher/admin role required."}), file=sys.stderr)
            sys.exit(1)
        df = repo.export_deidentified_cohort_df(
            user, latest_only=not args.all_visits, include_synthetic=args.include_synthetic,
        )
        df.to_csv(args.out, index=False)
        print(json.dumps({"exported_rows": len(df), "out": str(Path(args.out).resolve())}, indent=2))


if __name__ == "__main__":
    main()

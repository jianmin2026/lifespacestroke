"""Check the v1.0.2 verification tables and emit a full-precision JSON summary."""
import argparse
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parent


def table(name):
    return pd.read_csv(ROOT / (name + ".csv"), float_precision="round_trip")


def check_simulation(data):
    records = table("replicates")
    assert len(records) == 900
    pd.testing.assert_frame_equal(records, pd.DataFrame(data["replicates"]), check_exact=True)
    c = records[records.study == "C"]
    np.testing.assert_array_equal(c.abs_slope_err, abs(c.slope - 1))
    assert records.loc[records.method == "group", "overlap"].eq(0).all()
    for name, key, count in (("summary", "summary", 74), ("paired_wilcoxon", "first_minus_second", 46)):
        frame = table(name)
        assert len(frame) == count
        pd.testing.assert_frame_equal(frame, pd.DataFrame(data[key]), check_exact=True)
        for row in frame.itertuples():
            group = records[(records.study == row.study) & (records.n == row.n)]
            x = group.pivot(index="rep", columns="method", values=row.metric)
            assert len(x) == row.R == 100 and np.isfinite(x).all().all()
            if name == "summary":
                values = x[row.method]
            else:
                a, b = x[row.first], x[row.second]
                values = a - b
                p = wilcoxon(a, b, alternative="two-sided").pvalue if values.ne(0).any() else 1.
                np.testing.assert_allclose(row.p, p, rtol=1e-12)
                if row.metric == "residual_icc":
                    assert np.isnan(row.n_improved) and np.isnan(row.pct_improved)
                else:
                    if row.metric.endswith("auc"):
                        better = b > a
                    elif row.metric in ("slope", "test_slope", "external_slope", "eo"):
                        better = abs(b - 1) < abs(a - 1)
                    else:
                        better = abs(b) < abs(a)
                    assert row.n_improved == better.sum()
                    assert row.pct_improved == 100 * better.sum() / len(x)
            np.testing.assert_allclose([row.mean, row.sd, row.mc_se],
                                       [values.mean(), values.std(), values.sem()], atol=1e-15)
    bench = table("benchmark")
    pd.testing.assert_frame_equal(bench, pd.DataFrame(data["benchmark"]), check_exact=True)
    np.testing.assert_array_equal(bench.median_seconds, bench.filter(regex="^seconds_").median(axis=1))
    pii = table("pii_matrix").groupby("category").caught.agg(["size", "sum", "mean"])
    assert pii.to_dict("index") == data["pii"]


def test_receipt(path):
    log = path.read_text()
    count = int(re.search(r"collected (\d+) items", log)[1])
    assert log.count(" PASSED [") == count and f"{count} passed" in log.splitlines()[-1]
    assert not re.search(r"warnings?|skipped|failed|xfailed|xpassed", log.splitlines()[-1], re.I)
    return {"python": re.search(r"Python ([0-9.]+)", log)[1], "passed": count, "warnings": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("figure_dir", type=Path)
    parser.add_argument("pytest_logs", type=Path, nargs="+")
    args = parser.parse_args()
    cross = json.loads((ROOT / "cross_engine_verification.json").read_text())
    data = json.loads((ROOT / "simulation_and_scalability_results.json").read_text())
    demo = json.loads((args.figure_dir / "reproduced_metrics.json").read_text())
    bundle = json.loads((args.figure_dir / "demo_model_bundle.json").read_text())
    assert cross["package"] == data["versions"]["lifespacestroke"] == demo["package"] == "1.0.2"
    checks = table("cross_engine_table")
    pd.testing.assert_frame_equal(checks, pd.DataFrame(cross["results"]), check_exact=True)
    assert checks.groupby("N").size().to_dict() == {240: 35, 225: 22}
    assert checks.passed.all() and (checks.max_abs_diff < checks.tolerance).all()
    check_simulation(data)
    assert bundle["validation_metrics"] == demo["temporal_metrics"]
    metrics = checks.set_index("metric").python
    for method in ("logistic", "intercept_only"):
        result = demo["recalibration_" + method]
        prefix = "logistic_recalibration" if method == "logistic" else method
        for phase, model in (("heldout_before", "transport"), ("heldout_after", prefix)):
            for key in ("auc", "brier", "calibration_slope", "calibration_intercept"):
                np.testing.assert_allclose(result[phase][key], metrics[model + "_" + key], atol=1e-12)
    for item in demo["input_scenarios_case72m"]["ranked_single_inputs"]:
        selected = item["scenario"].split("_")[0] in bundle["selected_features"]
        assert item["selected_in_model"] == selected
        assert item["display_note"] == ("" if selected else "(not selected)")
    report = dict(versions=data["versions"], pytest=[test_receipt(p) for p in args.pytest_logs],
                  R=cross["R"], cross_engine=checks.groupby("N").agg(
                      passed=("passed", "sum"), max_abs_diff=("max_abs_diff", "max")).to_dict("index"),
                  settings=data["settings"], summary=data["summary"], first_minus_second=data["first_minus_second"],
                  benchmark=data["benchmark"], pii=data["pii"], figure4=demo, model=bundle)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

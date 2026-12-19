"""lifespacestroke: Post-stroke life-space mobility clinical assessment and prediction toolkit."""

from .scoring_lsa import score_lsa, evaluate_lsa_change
from .scoring_scales import (
    score_barthel,
    score_tug,
    score_mmse,
    score_gds15,
    score_mfes,
    score_ssrs,
    score_patient_record,
    score_cohort_dataframe,
)
from .clinical_profile import (
    build_webber_profile,
    generate_nursing_foci,
    plot_patient_conical_profile,
    render_clinical_report_html,
)
from .prediction_model import (
    estimate_sample_size,
    build_univariate_table,
    fit_and_validate_model,
    predict_individual_risk,
    save_model_bundle,
    load_model_bundle,
    plot_validation_panel,
    recalibrate_model_bundle,
    benchmark_prediction_models,
    evaluate_input_scenarios,
    simulate_rehab_interventions,
)
from .security_auth import (
    AuthError,
    FieldCipher,
    PermissionDeniedError,
    PIIDetectedError,
    ROLE_PERMISSIONS,
    SessionManager,
    hash_password,
    validate_no_pii,
    validate_study_id,
    verify_password,
)
from .storage_db import ClinicalRepository
from .synthetic_cohort import generate_demo_cohort

__version__ = "1.0.2"

__all__ = [
    "__version__",
    "score_lsa",
    "evaluate_lsa_change",
    "score_barthel",
    "score_tug",
    "score_mmse",
    "score_gds15",
    "score_mfes",
    "score_ssrs",
    "score_patient_record",
    "score_cohort_dataframe",
    "build_webber_profile",
    "generate_nursing_foci",
    "plot_patient_conical_profile",
    "render_clinical_report_html",
    "estimate_sample_size",
    "build_univariate_table",
    "fit_and_validate_model",
    "predict_individual_risk",
    "save_model_bundle",
    "load_model_bundle",
    "plot_validation_panel",
    "generate_demo_cohort",
    "AuthError",
    "FieldCipher",
    "PermissionDeniedError",
    "PIIDetectedError",
    "ROLE_PERMISSIONS",
    "SessionManager",
    "hash_password",
    "validate_no_pii",
    "validate_study_id",
    "verify_password",
    "ClinicalRepository",
    "recalibrate_model_bundle",
    "benchmark_prediction_models",
    "evaluate_input_scenarios",
    "simulate_rehab_interventions",
]

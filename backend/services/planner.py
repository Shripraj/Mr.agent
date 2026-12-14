from schemas import Plan, CleaningStep, Understanding, MLConfig
from services import ml

def build_plan(profile: dict, und: Understanding) -> Plan:
    steps, i = [], 0
    def add(op, col, reason, impact="", risk="low"):
        nonlocal i; i += 1
        steps.append(CleaningStep(id=f"s{i}", op=op, column=col, reason=reason, impact=impact, risk=risk))
    cps, n = profile["column_profiles"], profile["rows"]
    for c in cps:
        if c.get("whitespace_issues"): add("strip_whitespace", c["name"], f"{c['whitespace_issues']} values have leading/trailing spaces.", f"{c['whitespace_issues']} cells")
    for c in cps:
        if c["kind"] == "numeric_text": add("convert_numeric", c["name"], "Stored as text but contains numbers (currency/percent symbols removed).", "dtype change", "medium")
        if c["kind"] == "date_text": add("parse_dates", c["name"], "Stored as text but contains dates.", "dtype change")
    if profile["duplicate_rows"]: add("drop_duplicates", None, f"{profile['duplicate_rows']} exact duplicate rows.", f"-{profile['duplicate_rows']} rows")
    for c in cps:
        m, pct = c["missing"], c["missing_pct"]
        if not m: continue
        if pct >= 60: add("drop_column", c["name"], f"{pct}% of values are missing; column is unreliable.", "column removed", "high")
        elif c["kind"] in ("numeric", "numeric_text"): add("fill_numeric_median", c["name"], f"{m} missing values ({pct}%) filled with the median (robust to outliers).", f"{m} cells", "medium" if pct > 10 else "low")
        elif c["kind"] in ("date_text", "datetime"): add("drop_rows_missing", c["name"], f"{m} rows lack a date and cannot be placed in time.", f"-{m} rows", "medium")
        else: add("fill_categorical_mode", c["name"], f"{m} missing values ({pct}%) filled with the most frequent value.", f"{m} cells", "medium" if pct > 10 else "low")
    for c in cps:
        if c["kind"] == "numeric" and c.get("outliers"):
            add("cap_outliers_iqr", c["name"], f"{c['outliers']} values outside 1.5×IQR bounds {[round(b,2) for b in c['outlier_bounds']]}; capped (winsorised). Reject if these are genuine extremes.", f"{c['outliers']} cells", "medium")
    pred = [m for m in und.mappings if m.analysis_type == "prediction" and m.target]
    num_targets = [c["name"] for c in cps if c["kind"] in ("numeric", "numeric_text") and c["unique"] > 10]
    cat_targets = [c["name"] for c in cps if c["kind"] == "categorical" and 2 <= c["unique"] <= 10]
    target = pred[0].target if pred else (und.key_metrics[0] if und.key_metrics and und.key_metrics[0] in num_targets else (num_targets[0] if num_targets else None))
    opts = ml.options(n)
    enabled = bool(pred) and n >= 50
    models = [o["id"] for o in opts if o["recommended"] and o["id"] != "kmeans" and o["available"]] if enabled else []
    reason = ("A prediction/driver question was asked; models are compared by cross-validation." if enabled else
              "A prediction question was asked but the dataset has fewer than 50 rows; it will be reported as insufficient data." if pred else
              "No question requires modelling. You can still enable models below.")
    cfg = MLConfig(enabled=enabled, target=target, models=models, targets=num_targets + cat_targets, options=opts, reason=reason)
    analysis = ["Exploratory data analysis (distributions, correlations, missingness)"] + \
               [f"Q{k+1} [{m.analysis_type}]: {m.question}" for k, m in enumerate(und.mappings)] + \
               ["Machine learning (user-selected models, cross-validated)", "Validate every calculation with an independent recomputation", "Generate final PDF report"]
    return Plan(cleaning_steps=steps, analysis_steps=analysis, predictive_recommended=enabled, predictive_reason=reason, ml=cfg)

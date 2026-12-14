"""Deterministic, whitelisted analyses. Every number returned is computed here from the data."""
import math
import numpy as np, pandas as pd
from scipy import stats
from services import ml

def _f(x): 
    x = float(x); return None if (math.isnan(x) or math.isinf(x)) else x
def _fmt(x):
    if x is None: return "n/a"
    return f"{x:,.2f}" if abs(x) < 1e6 else f"{x:,.0f}"

def _insufficient(m, why, cols=None):
    return {"question": m.question, "analysis_type": m.analysis_type, "status": "insufficient", "columns": cols or m.columns,
            "answer": f"Cannot be answered reliably: {why}", "evidence_summary": why, "metrics": {}, "table": [],
            "chart": None, "caveats": [why], "default_recommendation": "Provide additional or cleaner data, or rephrase the question using exact column names."}

def _num(df, c): return pd.to_numeric(df[c], errors="coerce") if c in df else None
def _is_num(df, c): return c in df.columns and pd.api.types.is_numeric_dtype(df[c])

def _chart(cid, title, kind, x, y, xl, yl, **kw):
    return {"id": cid, "title": title, "kind": kind, "x": x, "y": y, "xlabel": xl, "ylabel": yl, **kw}

def eda(df: pd.DataFrame) -> dict:
    nums = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]
    out = {"rows": len(df), "columns": len(df.columns), "numeric_columns": nums, "stats": {}, "top_correlations": [], "charts": []}
    for c in nums:
        d = df[c].dropna()
        if len(d): out["stats"][c] = {k: _f(v) for k, v in d.describe().items()} | {"skew": _f(d.skew())}
    if len(nums) >= 2:
        cm = df[nums].corr(numeric_only=True); pairs = []
        for i, a in enumerate(nums):
            for b in nums[i + 1:]:
                v = cm.loc[a, b]
                if not np.isnan(v): pairs.append({"a": a, "b": b, "r": _f(v)})
        pairs.sort(key=lambda p: -abs(p["r"])); out["top_correlations"] = pairs[:8]
        if pairs:
            t = pairs[:8]
            out["charts"].append(_chart("eda_corr", "Strongest pairwise correlations (Pearson r)", "hbar", [f"{p['a']} ~ {p['b']}" for p in t], [p["r"] for p in t], "Pearson r", ""))
    for c in nums[:3]:
        d = df[c].dropna()
        if len(d) >= 5 and d.nunique() > 1:
            h, e = np.histogram(d, bins=min(20, max(5, int(math.sqrt(len(d))))))
            out["charts"].append(_chart(f"eda_hist_{c}", f"Distribution of {c}", "bar", [_f((e[i] + e[i + 1]) / 2) for i in range(len(h))], [int(v) for v in h], c, "Count"))
    return out

def _agg(s, how): return {"mean": s.mean, "sum": s.sum, "count": s.count, "median": s.median, "min": s.min, "max": s.max}[how]()

def run_question(m, df: pd.DataFrame, idx: int, ctx=None) -> dict:
    t = m.analysis_type; cid = f"q{idx+1}"
    if t == "missing_info": return _insufficient(m, m.rationale or "No matching columns found.")
    cols = [x for x in [m.target, m.group_by, m.time_column, *m.features] if x]
    for c in cols:
        if c not in df.columns: return _insufficient(m, f"Column '{c}' is not available (it may have been removed during cleaning).")
    if t != "prediction" and m.target and not (_is_num(df, m.target) or m.agg == "count"):
        return _insufficient(m, f"Column '{m.target}' is not numeric.")
    R = lambda **k: {"question": m.question, "analysis_type": t, "status": "ok", "columns": cols, "caveats": [], "table": [], "chart": None, "metrics": {}, **k}

    if t == "aggregate":
        s = df[m.target].dropna()
        if len(s) < 1: return _insufficient(m, f"No non-missing values in {m.target}.")
        val = _f(_agg(s, m.agg)); sd = s.describe()
        ci_txt = ""
        if m.agg == "mean" and len(s) >= 3 and s.std() > 0:
            lo, hi = stats.t.interval(.95, len(s) - 1, loc=s.mean(), scale=stats.sem(s)); ci_txt = f", 95% CI {_fmt(_f(lo))}–{_fmt(_f(hi))}"
        met = {"n": int(len(s)), m.agg: val, "mean": _f(s.mean()), "median": _f(s.median()), "std": _f(s.std()), "min": _f(s.min()), "max": _f(s.max())}
        r = R(answer=f"The {m.agg} of {m.target} is {_fmt(val)}{ci_txt} (n={len(s):,}).", metrics=met, headline=val, headline_kind="aggregate", target=m.target, agg=m.agg,
              evidence_summary=f"{m.target}: mean {_fmt(met['mean'])}, median {_fmt(met['median'])}, std {_fmt(met['std'])}, range {_fmt(met['min'])}–{_fmt(met['max'])}.",
              default_recommendation=f"Use the median ({_fmt(met['median'])}) alongside the mean when reporting {m.target}, especially if the two differ materially.")
        if (s.quantile(.75) - s.quantile(.25)) > 0 and abs(met["mean"] - met["median"]) > .3 * (s.quantile(.75) - s.quantile(.25)):
            r["caveats"].append(f"Mean ({_fmt(met['mean'])}) and median ({_fmt(met['median'])}) differ markedly; outliers or skew likely distort the mean. Prefer the median.")
        if len(s) >= 5 and s.nunique() > 1:
            h, e = np.histogram(s, bins=min(20, max(5, int(math.sqrt(len(s))))))
            r["chart"] = _chart(f"{cid}_hist", f"Distribution of {m.target}", "bar", [_f((e[i] + e[i + 1]) / 2) for i in range(len(h))], [int(v) for v in h], m.target, "Count")
        return r

    if t in ("group_compare", "top_n"):
        if not m.group_by: return _insufficient(m, "No grouping column identified.")
        sub = df[[m.group_by] + ([m.target] if m.target else [])].dropna()
        if m.target is None: sub["_one"] = 1; tgt = "_one"
        else: tgt = m.target
        g = sub.groupby(m.group_by)[tgt]
        res = g.agg(m.agg if m.target else "count"); cnt = g.size()
        tab = pd.DataFrame({"value": res, "n": cnt}).sort_values("value", ascending=False)
        if len(tab) < 2: return _insufficient(m, f"Only {len(tab)} group(s) found in {m.group_by}.")
        shown = tab.head(m.top_n if t == "top_n" else 15)
        met = {"groups": int(len(tab)), "n": int(cnt.sum()), "best": str(tab.index[0]), "best_value": _f(tab.value.iloc[0]),
               "worst": str(tab.index[-1]), "worst_value": _f(tab.value.iloc[-1])}
        cav = []
        if (tab.n < 5).any(): cav.append(f"{int((tab.n < 5).sum())} group(s) have fewer than 5 observations; their values are unstable.")
        stat_txt = ""
        if m.target:
            col = sub[tgt]; q1, q3 = col.quantile(.25), col.quantile(.75); nout = int(((col < q1 - 3 * (q3 - q1)) | (col > q3 + 3 * (q3 - q1))).sum())
            if nout: cav.append(f"{nout} extreme outlier(s) in {m.target} can dominate group {m.agg} values; consider capping them or comparing medians.")
            groups = [x.values for _, x in sub.groupby(m.group_by)[tgt] if len(x) >= 2]
            if len(groups) == 2:
                tt = stats.ttest_ind(groups[0], groups[1], equal_var=False); met["test"] = "Welch t-test"; met["p_value"] = _f(tt.pvalue); met["statistic"] = _f(tt.statistic)
            elif len(groups) >= 3:
                fa = stats.f_oneway(*groups); met["test"] = "one-way ANOVA"; met["p_value"] = _f(fa.pvalue); met["statistic"] = _f(fa.statistic)
            if len(groups) >= 2:
                allv = np.concatenate(groups); gm = allv.mean(); ssb = sum(len(g) * (g.mean() - gm) ** 2 for g in groups); sst = ((allv - gm) ** 2).sum()
                met["eta_squared"] = _f(ssb / sst) if sst else None
                try: met["kruskal_p"] = _f(stats.kruskal(*groups).pvalue)
                except ValueError: pass
            eta_txt = f"; effect size (eta squared) = {met['eta_squared']:.3f}" if met.get("eta_squared") is not None else ""
            if met.get("p_value") is not None:
                sig = met["p_value"] < 0.05
                stat_txt = f" Difference across groups is {'statistically significant' if sig else 'not statistically significant'} ({met['test']}, p={met['p_value']:.4f}{eta_txt})."
            else: cav.append("Too few observations per group for a significance test.")
        lab = f"{m.agg} of {m.target}" if m.target else "count"
        ans = (f"By {m.group_by}, '{met['best']}' has the highest {lab} ({_fmt(met['best_value'])}) and '{met['worst']}' the lowest ({_fmt(met['worst_value'])}).{stat_txt}"
               if t == "group_compare" else
               f"Top {len(shown)} {m.group_by} by {lab}: " + "; ".join(f"{i} ({_fmt(v)})" for i, v in shown.value.items()) + ".")
        return R(answer=ans, metrics=met, caveats=cav, headline=met["best_value"], headline_kind="group", group_by=m.group_by, target=m.target, agg=m.agg if m.target else "count",
                 table=[{m.group_by: str(i), lab: _f(r.value), "n": int(r.n)} for i, r in shown.iterrows()],
                 evidence_summary=f"{len(tab)} groups across {met['n']:,} rows; best {met['best']}={_fmt(met['best_value'])}, worst {met['worst']}={_fmt(met['worst_value'])}; smallest group has {int(tab.n.min())} rows, largest {int(tab.n.max())}.",
                 default_recommendation=f"Investigate what drives '{met['best']}' performance and whether it can be replicated for lower-performing {m.group_by} groups." + (" The observed gap is unlikely to be chance." if met.get("p_value") is not None and met["p_value"] < 0.05 else " Treat the gap with caution; it is not statistically confirmed."),
                 chart=_chart(f"{cid}_bar", f"{lab.capitalize()} by {m.group_by}", "bar", [str(i) for i in shown.index], [_f(v) for v in shown.value], m.group_by, lab))

    if t == "correlation":
        if not m.target: return _insufficient(m, "No numeric target column identified.")
        others = m.features or [c for c in df.columns if c != m.target and _is_num(df, c)]
        rows = []
        for o in others:
            if not _is_num(df, o): continue
            p = df[[m.target, o]].dropna()
            if len(p) >= 5 and p[m.target].nunique() > 1 and p[o].nunique() > 1:
                pr = stats.pearsonr(p[m.target], p[o]); sp = stats.spearmanr(p[m.target], p[o])
                rows.append({"feature": o, "pearson_r": _f(pr[0]), "p_value": _f(pr[1]), "spearman_rho": _f(sp[0]), "n": int(len(p))})
        if not rows: return _insufficient(m, "Fewer than 5 complete paired observations or no variation in the variables.")
        rows.sort(key=lambda r: -abs(r["pearson_r"])); top = rows[0]
        strength = lambda r: "very weak" if abs(r) < .2 else "weak" if abs(r) < .4 else "moderate" if abs(r) < .6 else "strong" if abs(r) < .8 else "very strong"
        direction = "positive" if top["pearson_r"] > 0 else "negative"
        ci_txt = ""
        if top["n"] > 3 and abs(top["pearson_r"]) < 1:
            z, se = math.atanh(top["pearson_r"]), 1 / math.sqrt(top["n"] - 3); ci_txt = f" [95% CI {math.tanh(z - 1.96 * se):.3f}, {math.tanh(z + 1.96 * se):.3f}]"
        sig = top["p_value"] is not None and top["p_value"] < .05
        ans = f"{m.target} has a {strength(top['pearson_r'])} {direction} correlation with {top['feature']} (r={top['pearson_r']:.3f}{ci_txt}, p={top['p_value']:.4g}, n={top['n']:,}); {'significant' if sig else 'not significant'} at 5%."
        ch = None
        if m.features and len(rows) == 1:
            p = df[[m.target, top["feature"]]].dropna()
            p = p.sample(min(len(p), 500), random_state=0)
            ch = _chart(f"{cid}_sc", f"{m.target} vs {top['feature']}", "scatter", [_f(v) for v in p[top["feature"]]], [_f(v) for v in p[m.target]], top["feature"], m.target)
        else:
            ch = _chart(f"{cid}_cor", f"Correlation of {m.target} with other numeric columns", "hbar", [r["feature"] for r in rows[:10]], [r["pearson_r"] for r in rows[:10]], "Pearson r", "")
        return R(answer=ans, metrics={"top_feature": top["feature"], **top}, table=rows[:10], chart=ch, headline=top["pearson_r"], headline_kind="correlation", feature=top["feature"], target=m.target,
                 caveats=["Correlation does not imply causation."] + ([] if sig else ["The relationship is not statistically significant."]),
                 evidence_summary=ans, default_recommendation=(f"Investigate whether {top['feature']} and {m.target} are causally linked (e.g. via a controlled test) before changing either one." if sig else f"Do not treat {top['feature']} and {m.target} as related based on this data."))

    if t == "trend":
        if not m.time_column or not m.target: return _insufficient(m, "Need both a date column and a numeric target.")
        d = df[[m.time_column, m.target]].dropna(); d[m.time_column] = pd.to_datetime(d[m.time_column], errors="coerce"); d = d.dropna()
        if len(d) < 4: return _insufficient(m, "Fewer than 4 dated observations.")
        span = (d[m.time_column].max() - d[m.time_column].min()).days
        freq, flab = ("MS", "month") if span > 60 else ("D", "day")
        ser = d.set_index(m.time_column)[m.target].resample(freq).agg("sum" if m.agg == "sum" else "mean").dropna()
        if len(ser) < 4: return _insufficient(m, f"Fewer than 4 {flab} periods of data.")
        x = np.arange(len(ser)); lr = stats.linregress(x, ser.values)
        first, last = float(ser.iloc[0]), float(ser.iloc[-1])
        pct = _f((last - first) / abs(first) * 100) if first else None
        dirn = "upward" if lr.slope > 0 else "downward"; sig = lr.pvalue < .05
        ans = (f"{m.target} ({'total' if m.agg=='sum' else 'average'} per {flab}) shows {"an" if dirn=="upward" else "a"} {dirn} trend of {_fmt(_f(lr.slope))} per {flab} "
               f"(R²={lr.rvalue**2:.3f}, p={lr.pvalue:.4g}); {'statistically significant' if sig else 'not statistically significant'}. First period {_fmt(first)} → last {_fmt(last)}" + (f" ({pct:+.1f}%)." if pct is not None else "."))
        return R(answer=ans, metrics={"periods": int(len(ser)), "freq": flab, "slope_per_period": _f(lr.slope), "r_squared": _f(lr.rvalue ** 2), "p_value": _f(lr.pvalue), "first": first, "last": last, "pct_change": pct},
                 headline=_f(lr.slope), headline_kind="trend", target=m.target, time_column=m.time_column, agg=m.agg, caveats=([] if sig else ["Trend is not statistically significant; fluctuation may be noise."]) + (["Fewer than 12 periods: seasonality cannot be assessed."] if len(ser) < 12 else []),
                 chart=_chart(f"{cid}_line", f"{m.target} over time", "line", [str(i.date()) for i in ser.index], [_f(v) for v in ser.values], "Date", m.target),
                 table=[{"period": str(i.date()), m.target: _f(v)} for i, v in ser.tail(12).items()],
                 evidence_summary=ans, default_recommendation=("Plan for the continuing " + dirn + " trajectory and monitor monthly." if sig else "Gather a longer history before acting on the apparent direction."))

    if t == "distribution":
        s = df[m.target].dropna()
        if len(s) < 5: return _insufficient(m, "Fewer than 5 values.")
        q1, q3 = s.quantile(.25), s.quantile(.75); iqr = q3 - q1; out = int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum())
        met = {"n": int(len(s)), "mean": _f(s.mean()), "median": _f(s.median()), "std": _f(s.std()), "skew": _f(s.skew()), "q1": _f(q1), "q3": _f(q3), "outliers_iqr": out}
        h, e = np.histogram(s, bins=min(20, max(5, int(math.sqrt(len(s))))))
        ans = f"{m.target}: median {_fmt(met['median'])}, IQR {_fmt(met['q1'])}–{_fmt(met['q3'])}, skewness {met['skew']:.2f}, {out} outlier(s) by the 1.5×IQR rule (n={len(s):,})."
        return R(answer=ans, metrics=met, headline=met["median"], headline_kind="aggregate", agg="median", target=m.target, evidence_summary=ans,
                 default_recommendation="Prefer robust statistics (median/IQR) when the distribution is skewed or has outliers.",
                 chart=_chart(f"{cid}_hist", f"Distribution of {m.target}", "bar", [_f((e[i] + e[i + 1]) / 2) for i in range(len(h))], [int(v) for v in h], m.target, "Count"))

    if t == "prediction":
        return predict(m, df, cid, R, ctx)
    return _insufficient(m, f"Unsupported analysis type {t}")

def predict_legacy(m, df, cid, R):
    if not m.target or not _is_num(df, m.target): return _insufficient(m, "Prediction target must be a numeric column.")
    feats = [f for f in (m.features or [c for c in df.columns if c != m.target]) if f in df.columns and f != m.target and f != m.time_column]
    X = pd.DataFrame(index=df.index)
    for f in feats:
        if _is_num(df, f) and not pd.api.types.is_bool_dtype(df[f]): X[f] = df[f]
        elif not pd.api.types.is_datetime64_any_dtype(df[f]) and 1 < df[f].nunique() <= 10:
            X = X.join(pd.get_dummies(df[f].astype("object"), prefix=f, drop_first=True, dtype=float))
    d = X.join(df[m.target]).dropna()
    if X.shape[1] == 0: return _insufficient(m, "No usable predictor columns (numeric or low-cardinality categorical).")
    if len(d) < 50: return _insufficient(m, f"Only {len(d)} complete rows; at least 50 are required for a reliable predictive model.")
    if len(d) < 10 * X.shape[1]: X = X.iloc[:, :max(1, len(d) // 10)]; d = X.join(df[m.target]).dropna()
    rng = np.random.RandomState(42); perm = rng.permutation(len(d)); cut = int(len(d) * .8)
    tr, te = d.iloc[perm[:cut]], d.iloc[perm[cut:]]
    cols = list(X.columns); mu, sd = tr[cols].mean(), tr[cols].std().replace(0, 1)
    A = lambda z: np.c_[np.ones(len(z)), ((z[cols] - mu) / sd).values]
    y = tr[m.target].values; beta, *_ = np.linalg.lstsq(A(tr), y, rcond=None)
    pred = A(te) @ beta; yt = te[m.target].values
    sse = float(((yt - pred) ** 2).sum()); sst = float(((yt - yt.mean()) ** 2).sum()); r2 = 1 - sse / sst if sst else float("nan")
    base_rmse = float(np.sqrt(((yt - y.mean()) ** 2).mean())); rmse = float(np.sqrt(sse / len(yt))); mae = float(np.abs(yt - pred).mean())
    coefs = sorted([{"feature": c, "std_coefficient": _f(b)} for c, b in zip(cols, beta[1:])], key=lambda r: -abs(r["std_coefficient"]))
    weak = r2 < .1
    ans = (f"A linear model predicts {m.target} with held-out R²={r2:.3f}, RMSE={_fmt(rmse)} (baseline mean-predictor RMSE {_fmt(base_rmse)}), trained on {len(tr):,} and tested on {len(te):,} rows. "
           f"Strongest standardized driver: {coefs[0]['feature']}." + (" Predictive power is weak." if weak else ""))
    return R(answer=ans, metrics={"r2_test": _f(r2), "rmse_test": _f(rmse), "mae_test": _f(mae), "baseline_rmse": _f(base_rmse), "n_train": len(tr), "n_test": len(te), "n_features": len(cols), "top_driver": coefs[0]["feature"]},
             table=coefs[:10], headline=_f(r2), headline_kind="prediction", target=m.target, features=cols, evidence_summary=ans,
             caveats=["Linear model with 80/20 random split; associations are not causal."] + (["Model explains little variance; do not use for forecasting."] if weak else []),
             default_recommendation=(f"Focus on {coefs[0]['feature']} as the primary lever and validate causally." if not weak else "Collect additional predictive variables before using this model for decisions."),
             chart=_chart(f"{cid}_coef", f"Standardized drivers of {m.target}", "hbar", [c["feature"] for c in coefs[:10]], [c["std_coefficient"] for c in coefs[:10]], "Standardized coefficient", ""))


# ----------------------------------------------------------------------------- machine learning results
def _insufficient_q(question, atype, why):
    return {"question": question, "analysis_type": atype, "status": "insufficient", "columns": [], "answer": f"Cannot be answered reliably: {why}",
            "evidence_summary": why, "metrics": {}, "table": [], "chart": None, "caveats": [why],
            "default_recommendation": "Provide additional or cleaner data, or choose a different target."}

def model_result(question, res, cid, exclude=()):
    if res["status"] != "ok": return _insufficient_q(question, "prediction", res["reason"])
    reg = res["task"] == "regression"; best = next(r for r in res["models"] if r["id"] == res["best"]); top = res["importance"][0]["feature"] if res["importance"] else "n/a"
    if reg:
        key, met = "test_r2", {"cv_score": best["cv_score"], "cv_std": best["cv_std"], "test_r2": best["test_r2"], "test_rmse": best["test_rmse"], "baseline_rmse": res["baseline"]["rmse"]}
        ans = (f"Best model: {res['best_label']} with cross-validated R²={best['cv_score']:.3f} (±{best['cv_std']:.3f}), held-out R²={best['test_r2']:.3f} and RMSE={_fmt(best['test_rmse'])} "
               f"versus {_fmt(res['baseline']['rmse'])} for a mean-only baseline. Strongest driver: {top}.")
        weak = best["cv_score"] is None or best["cv_score"] < .1
    else:
        key, met = "test_accuracy", {"cv_score": best["cv_score"], "cv_std": best["cv_std"], "test_accuracy": best["test_accuracy"], "test_f1": best["test_f1"], "baseline_accuracy": res["baseline"]["accuracy"]}
        ans = (f"Best model: {res['best_label']} with cross-validated macro-F1={best['cv_score']:.3f} (±{best['cv_std']:.3f}), held-out accuracy={best['test_accuracy']:.3f} "
               f"versus {res['baseline']['accuracy']:.3f} for always predicting the majority class. Strongest driver: {top}.")
        weak = best["test_accuracy"] <= res["baseline"]["accuracy"] + .02
    cav = list(res["notes"]) + ["Permutation importance shows association with the target, not causation."]
    if weak: cav.append("The model barely beats the baseline; do not use it for decisions.")
    if best["cv_score"] is not None and best.get("test_r2" if reg else "test_f1") is not None and abs(best["cv_score"] - best.get("test_r2" if reg else "test_f1")) > .15: cav.append("Cross-validated and held-out scores differ noticeably; the estimate is uncertain.")
    return {"question": question, "analysis_type": "prediction", "status": "ok", "columns": [res["target"]], "caveats": cav, "answer": ans, "evidence_summary": ans,
            "metrics": {**met, "task": res["task"], "best_model": res["best_label"], "n": res["n"], "n_features": res["n_features"], "engine": res["engine"]},
            "table": res["models"], "headline": best[key], "headline_kind": "modelling", "target": res["target"],
            "ml_spec": {"target": res["target"], "models": [r["id"] for r in res["models"]], "exclude": list(exclude)},
            "default_recommendation": (f"Treat '{top}' as the leading candidate lever for {res['target']} and confirm with a controlled test." if not weak else "Collect more predictive variables before using any model for decisions."),
            "chart": _chart(f"{cid}_imp", f"Drivers of {res['target']} ({res['best_label']})", "hbar", [i["feature"] for i in res["importance"]], [i["importance"] for i in res["importance"]], "Permutation importance", "")}

def cluster_result(df, cid="km"):
    q = "Customer / record segmentation (K-means)"; res = ml.run_kmeans(df)
    if res["status"] != "ok": return _insufficient_q(q, "clustering", res["reason"])
    weak = res["silhouette"] < .25
    ans = f"The data separates into {res['k']} segments (silhouette={res['silhouette']:.3f}, n={res['n']:,}). Segments differ most on {', '.join(res['top_features'])}."
    return {"question": q, "analysis_type": "clustering", "status": "ok", "columns": res["features"], "answer": ans, "evidence_summary": ans,
            "metrics": {"k": res["k"], "silhouette": res["silhouette"], "n": res["n"], "sizes": res["sizes"]}, "table": res["table"], "headline": res["silhouette"], "headline_kind": "clustering",
            "caveats": ["Segments are descriptive groupings, not proven categories."] + (["Silhouette below 0.25 indicates weak cluster structure."] if weak else []),
            "default_recommendation": "Review each segment's profile and tailor actions per segment." if not weak else "Cluster structure is weak; avoid segment-specific decisions.",
            "chart": _chart(f"{cid}_sizes", "Segment sizes", "bar", [f"Segment {i+1}" for i in range(res["k"])], res["sizes"], "Segment", "Rows")}

def predict(m, df, cid, R, ctx=None):
    ctx = ctx or {}; models = ctx.get("models") or ["linear_regression", "random_forest"]; cache = ctx.setdefault("cache", {})
    key = (m.target, tuple(models))
    if not m.target: return _insufficient(m, "No target column identified for prediction.")
    if key not in cache: cache[key] = ml.run_models(df, m.target, models, [c for c in [m.time_column] if c])
    out = model_result(m.question, cache[key], cid, [c for c in [m.time_column] if c]); out["columns"] = [x for x in [m.target, *m.features] if x]; return out

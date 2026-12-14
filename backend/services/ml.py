"""Model training and evaluation. Uses scikit-learn when importable; otherwise falls back to a NumPy
linear model so the app still works on locked-down machines. Fixed seeds make every run reproducible."""
import math
import numpy as np, pandas as pd
try:
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LinearRegression, LogisticRegression
    from sklearn.ensemble import (RandomForestRegressor, RandomForestClassifier,
                                  GradientBoostingRegressor, GradientBoostingClassifier)
    from sklearn.model_selection import train_test_split, KFold, StratifiedKFold, cross_val_score
    from sklearn.metrics import r2_score, mean_squared_error, mean_absolute_error, accuracy_score, f1_score, silhouette_score
    from sklearn.inspection import permutation_importance
    from sklearn.cluster import KMeans
    SK = True
except Exception:
    SK = False

SEED = 42
LABELS = {"linear_regression": "Linear / logistic regression", "random_forest": "Random forest",
          "gradient_boosting": "Gradient boosting", "kmeans": "K-means clustering"}

def _f(x):
    x = float(x); return None if (math.isnan(x) or math.isinf(x)) else x

def options(n_rows):
    return [{"id": "linear_regression", "label": LABELS["linear_regression"], "recommended": True, "available": True},
            {"id": "random_forest", "label": LABELS["random_forest"], "recommended": n_rows >= 100, "available": SK},
            {"id": "gradient_boosting", "label": LABELS["gradient_boosting"], "recommended": False, "available": SK},
            {"id": "kmeans", "label": LABELS["kmeans"], "recommended": False, "available": SK}]

def _bad(why): return {"status": "insufficient", "reason": why}

def prepare(df, target, exclude=()):
    if target not in df.columns: return f"Target '{target}' is not in the data."
    y = df[target]
    if pd.api.types.is_numeric_dtype(y) and not pd.api.types.is_bool_dtype(y): task = "regression"
    else:
        task = "classification"
        if not 2 <= y.nunique() <= 10: return f"Target '{target}' has {y.nunique()} distinct values; classification needs 2–10 classes."
    X, notes = pd.DataFrame(index=df.index), []
    for c in df.columns:
        if c == target or c in exclude: continue
        s = df[c]
        if pd.api.types.is_datetime64_any_dtype(s): continue
        if pd.api.types.is_bool_dtype(s) or pd.api.types.is_numeric_dtype(s): X[c] = s.astype(float)
        elif 2 <= s.nunique() <= 10: X = X.join(pd.get_dummies(s.astype("object"), prefix=c, drop_first=True, dtype=float))
        else: notes.append(f"'{c}' was excluded (free text or too many categories).")
    d = X.join(y.rename("__target__")).dropna()
    X, y = d.drop(columns="__target__"), d["__target__"]
    X = X.loc[:, X.nunique() > 1]
    if X.shape[1] == 0: return "No usable predictor columns."
    if task == "regression":
        for c in X.columns:
            if X[c].nunique() > 2:
                r = np.corrcoef(X[c], y)[0, 1]
                if not np.isnan(r) and abs(r) >= 0.98: notes.append(f"'{c}' is almost perfectly correlated with the target (r={r:.3f}); it may leak the answer and inflate accuracy.")
    return X, y, task, notes

def _make(name, task):
    if task == "regression":
        return {"linear_regression": lambda: make_pipeline(StandardScaler(), LinearRegression()),
                "random_forest": lambda: RandomForestRegressor(n_estimators=200, min_samples_leaf=2, random_state=SEED, n_jobs=1),
                "gradient_boosting": lambda: GradientBoostingRegressor(random_state=SEED)}[name]()
    return {"linear_regression": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
            "random_forest": lambda: RandomForestClassifier(n_estimators=200, min_samples_leaf=2, random_state=SEED, n_jobs=1),
            "gradient_boosting": lambda: GradientBoostingClassifier(random_state=SEED)}[name]()

def run_models(df, target, models, exclude=()):
    models = [m for m in models if m in ("linear_regression", "random_forest", "gradient_boosting")] or ["linear_regression"]
    prep = prepare(df, target, exclude)
    if isinstance(prep, str): return _bad(prep)
    X, y, task, notes = prep; n = len(X)
    if n < 50: return _bad(f"Only {n} complete rows; at least 50 are required for a reliable model.")
    if n > 20000:
        idx = np.random.RandomState(SEED).choice(n, 20000, replace=False); X, y = X.iloc[idx], y.iloc[idx]; n = 20000
        notes.append("Modelled on a random sample of 20,000 rows for speed.")
    if n < 10 * X.shape[1]: notes.append("Fewer than 10 rows per predictor; estimates may be unstable.")
    if not SK:
        if task != "regression": return _bad("Classification needs scikit-learn, which is not available.")
        return _numpy_linear(X, y, notes, target)
    reg = task == "regression"
    if not reg and y.value_counts().min() < 5: return _bad("At least one class has fewer than 5 rows.")
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=.2, random_state=SEED, stratify=None if reg else y)
    cv = KFold(5, shuffle=True, random_state=SEED) if reg else StratifiedKFold(5, shuffle=True, random_state=SEED)
    scoring = "r2" if reg else "f1_macro"; rows, fitted = [], {}
    for name in models:
        sc = cross_val_score(_make(name, task), X, y, cv=cv, scoring=scoring)
        mdl = _make(name, task).fit(Xtr, ytr); p = mdl.predict(Xte); fitted[name] = mdl
        row = {"id": name, "model": LABELS[name], "cv_score": _f(sc.mean()), "cv_std": _f(sc.std())}
        if reg: row.update(test_r2=_f(r2_score(yte, p)), test_rmse=_f(math.sqrt(mean_squared_error(yte, p))), test_mae=_f(mean_absolute_error(yte, p)))
        else: row.update(test_accuracy=_f(accuracy_score(yte, p)), test_f1=_f(f1_score(yte, p, average="macro")))
        rows.append(row)
    base = {"rmse": _f(math.sqrt(((yte - ytr.mean()) ** 2).mean()))} if reg else {"accuracy": _f((yte == ytr.mode().iloc[0]).mean())}
    best = max(rows, key=lambda r: r["cv_score"] if r["cv_score"] is not None else -9)
    pi = permutation_importance(fitted[best["id"]], Xte, yte, n_repeats=5, random_state=SEED, scoring=scoring, n_jobs=1)
    imp = sorted([{"feature": c, "importance": _f(v)} for c, v in zip(X.columns, pi.importances_mean)], key=lambda r: -(r["importance"] or 0))[:10]
    return {"status": "ok", "task": task, "target": target, "n": n, "n_features": X.shape[1], "engine": "scikit-learn", "models": rows,
            "best": best["id"], "best_label": best["model"], "baseline": base, "importance": imp, "notes": notes}

def _numpy_linear(X, y, notes, target):
    A, v = X.values.astype(float), y.values.astype(float); rng = np.random.RandomState(SEED); perm = rng.permutation(len(A))
    cut = int(.8 * len(A)); tr, te = perm[:cut], perm[cut:]
    def fit(idx):
        mu, sd = A[idx].mean(0), A[idx].std(0); sd[sd == 0] = 1
        b = np.linalg.lstsq(np.c_[np.ones(len(idx)), (A[idx] - mu) / sd], v[idx], rcond=None)[0]
        return lambda M: np.c_[np.ones(len(M)), (M - mu) / sd] @ b
    r2 = lambda t, p: 1 - ((t - p) ** 2).sum() / ((t - t.mean()) ** 2).sum()
    rmse = lambda t, p: math.sqrt(((t - p) ** 2).mean())
    pred = fit(tr); p = pred(A[te]); folds = np.array_split(perm, 5)
    cvs = [r2(v[f], fit(np.concatenate([g for g in folds if g is not f]))(A[f])) for f in folds]
    base_r = rmse(v[te], p); imp = []
    for j, c in enumerate(X.columns):
        M = A[te].copy(); rng.shuffle(M[:, j]); imp.append({"feature": c, "importance": _f(rmse(v[te], pred(M)) - base_r)})
    imp.sort(key=lambda r: -(r["importance"] or 0))
    row = {"id": "linear_regression", "model": LABELS["linear_regression"], "cv_score": _f(np.mean(cvs)), "cv_std": _f(np.std(cvs)),
           "test_r2": _f(r2(v[te], p)), "test_rmse": _f(base_r), "test_mae": _f(np.abs(v[te] - p).mean())}
    notes = notes + ["scikit-learn is unavailable; only the linear model was run."]
    return {"status": "ok", "task": "regression", "target": target, "n": len(A), "n_features": A.shape[1], "engine": "numpy", "models": [row],
            "best": "linear_regression", "best_label": row["model"], "baseline": {"rmse": _f(rmse(v[te], v[tr].mean()))}, "importance": imp[:10], "notes": notes}

def run_kmeans(df, exclude=()):
    if not SK: return _bad("K-means needs scikit-learn, which is not available.")
    cols = [c for c in df.columns if c not in exclude and pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c]) and df[c].nunique() > 5]
    d = df[cols].dropna()
    if len(cols) < 2 or len(d) < 30: return _bad("Clustering needs at least 2 numeric columns and 30 complete rows.")
    Z = StandardScaler().fit_transform(d); best = None
    for k in range(2, 7):
        km = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit(Z)
        s = silhouette_score(Z, km.labels_, sample_size=min(len(d), 2000), random_state=SEED)
        if best is None or s > best[0]: best = (s, k, km)
    s, k, km = best; d = d.assign(cluster=km.labels_)
    prof, sizes = d.groupby("cluster")[cols].mean(), d["cluster"].value_counts().sort_index()
    spread = (prof - prof.mean()).abs().div(d[cols].std()).max(); top = list(spread.sort_values(ascending=False).index[:4])
    return {"status": "ok", "k": int(k), "silhouette": _f(s), "n": int(len(d)), "features": cols, "top_features": top,
            "sizes": [int(v) for v in sizes.values],
            "table": [{"cluster": int(i) + 1, "n": int(sizes[i]), **{c: _f(prof.loc[i, c]) for c in top}} for i in prof.index]}

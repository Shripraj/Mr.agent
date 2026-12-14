import numpy as np, pandas as pd
from pathlib import Path

def load_dataframe(path) -> pd.DataFrame:
    p = Path(path)
    if p.suffix.lower() == ".csv":
        try: return pd.read_csv(p)
        except UnicodeDecodeError: return pd.read_csv(p, encoding="latin-1")
    return pd.read_excel(p)

def _py(v):
    if isinstance(v, (np.integer,)): return int(v)
    if isinstance(v, (np.floating,)): return None if np.isnan(v) else float(v)
    if isinstance(v, (pd.Timestamp,)): return v.isoformat()
    return v

def infer_kind(s: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(s): return "boolean"
    if pd.api.types.is_numeric_dtype(s): return "numeric"
    if pd.api.types.is_datetime64_any_dtype(s): return "datetime"
    nn = s.dropna().astype(str)
    if len(nn) == 0: return "empty"
    num = pd.to_numeric(nn.str.replace(r"[,$%\s]", "", regex=True), errors="coerce")
    if num.notna().mean() > 0.9: return "numeric_text"
    if nn.str.contains(r"\d{1,4}[-/]\d{1,2}[-/]\d{1,4}").mean() > 0.9:
        if pd.to_datetime(nn, errors="coerce", format="mixed").notna().mean() > 0.9: return "date_text"
    return "categorical"

def profile(df: pd.DataFrame) -> dict:
    n = len(df)
    cols = []
    for c in df.columns:
        s = df[c]; kind = infer_kind(s)
        info = {"name": str(c), "dtype": str(s.dtype), "kind": kind,
                "missing": int(s.isna().sum()), "missing_pct": round(float(s.isna().mean() * 100), 2) if n else 0,
                "unique": int(s.nunique(dropna=True))}
        if kind == "numeric":
            d = s.dropna().astype(float)
            if len(d):
                q1, q3 = d.quantile(.25), d.quantile(.75); iqr = q3 - q1
                lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
                info.update(mean=_py(d.mean()), std=_py(d.std()), min=_py(d.min()), q1=_py(q1),
                            median=_py(d.median()), q3=_py(q3), max=_py(d.max()), skew=_py(d.skew()),
                            outliers=int(((d < lo) | (d > hi)).sum()), outlier_bounds=[_py(lo), _py(hi)])
        elif kind in ("categorical", "boolean"):
            vc = s.value_counts().head(5)
            info["top_values"] = {str(k): int(v) for k, v in vc.items()}
            st = s.dropna().astype(str)
            info["whitespace_issues"] = int((st != st.str.strip()).sum())
        cols.append(info)
    return {"rows": n, "columns": len(df.columns), "duplicate_rows": int(df.duplicated().sum()),
            "total_missing": int(df.isna().sum().sum()), "column_profiles": cols,
            "preview": [{k: _py(v) for k, v in r.items()} for r in df.head(8).to_dict("records")]}

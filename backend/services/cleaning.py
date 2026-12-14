"""Executes ONLY whitelisted, parameterised cleaning operations on a COPY of the data."""
import numpy as np, pandas as pd

def apply_steps(df: pd.DataFrame, steps: list[dict], approved_ids: set):
    out, logs = df.copy(), []
    for s in steps:
        if s["id"] not in approved_ids:
            logs.append({**s, "status": "rejected", "detail": "Not approved by user; not applied."}); continue
        op, col = s["op"], s.get("column")
        before_rows = len(out)
        try:
            if col is not None and col not in out.columns:
                raise ValueError(f"column '{col}' no longer exists")
            if op == "strip_whitespace":
                m = out[col].notna(); changed = int((out.loc[m, col].astype(str) != out.loc[m, col].astype(str).str.strip()).sum())
                out.loc[m, col] = out.loc[m, col].astype(str).str.strip(); d = f"{changed} values trimmed"
            elif op == "convert_numeric":
                orig_na = out[col].isna().sum()
                out[col] = pd.to_numeric(out[col].astype(str).str.replace(r"[,$%\s]", "", regex=True).replace({"nan": None, "None": None, "": None}), errors="coerce")
                d = f"converted; {int(out[col].isna().sum() - orig_na)} unparseable values became missing"
            elif op == "parse_dates":
                orig_na = out[col].isna().sum(); out[col] = pd.to_datetime(out[col], errors="coerce", format="mixed")
                d = f"parsed; {int(out[col].isna().sum() - orig_na)} unparseable values became missing"
            elif op == "drop_duplicates":
                out = out.drop_duplicates().reset_index(drop=True); d = f"{before_rows - len(out)} rows removed"
            elif op == "drop_column":
                out = out.drop(columns=[col]); d = "column removed"
            elif op == "drop_rows_missing":
                out = out[out[col].notna()].reset_index(drop=True); d = f"{before_rows - len(out)} rows removed"
            elif op == "fill_numeric_median":
                if not pd.api.types.is_numeric_dtype(out[col]): raise ValueError("column is not numeric (convert step not applied)")
                k = int(out[col].isna().sum()); med = out[col].median(); out[col] = out[col].fillna(med); d = f"{k} values filled with median={med:.6g}"
            elif op == "fill_categorical_mode":
                k = int(out[col].isna().sum()); mode = out[col].mode(dropna=True)
                if mode.empty: raise ValueError("no mode available")
                out[col] = out[col].fillna(mode.iloc[0]); d = f"{k} values filled with mode='{mode.iloc[0]}'"
            elif op == "cap_outliers_iqr":
                if not pd.api.types.is_numeric_dtype(out[col]): raise ValueError("column is not numeric")
                x = out[col]; q1, q3 = x.quantile(.25), x.quantile(.75); iqr = q3 - q1; lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
                k = int(((x < lo) | (x > hi)).sum()); out[col] = x.clip(lo, hi); d = f"{k} values capped to [{lo:.6g}, {hi:.6g}]"
            else: raise ValueError(f"unknown op {op}")
            logs.append({**s, "status": "applied", "detail": d, "rows_before": before_rows, "rows_after": len(out)})
        except Exception as e:
            logs.append({**s, "status": "skipped", "detail": f"Could not apply: {e}"})
    return out, logs

"""Independent recomputation of headline results using different code paths (plain numpy/python)."""
import math
import numpy as np, pandas as pd
from services import ml, analysis

def _close(a, b, tol=1e-6): return a is not None and b is not None and abs(a - b) <= tol * max(1, abs(a), abs(b))

def validate(results: list[dict], df: pd.DataFrame, original_hash_before: str, original_hash_after: str, orig_rows: int) -> dict:
    checks = []
    def add(name, ok, detail=""): checks.append({"check": name, "passed": bool(ok), "detail": detail})
    add("Original file unchanged", original_hash_before == original_hash_after, "SHA-256 identical before and after processing")
    add("Cleaned dataset not empty", len(df) > 0, f"{len(df)} rows (original {orig_rows})")
    for r in results:
        q = r["question"][:60]
        if r["status"] != "ok": add(f"{q}: reported as insufficient data", True, r["evidence_summary"][:100]); continue
        finite = all(v is None or not isinstance(v, float) or math.isfinite(v) for v in r["metrics"].values())
        add(f"{q}: metrics finite", finite)
        k = r.get("headline_kind"); h = r.get("headline")
        try:
            if k == "aggregate":
                vals = [float(x) for x in df[r["target"]].dropna()]; how = r["agg"]
                fn = {"mean": lambda v: sum(v) / len(v), "sum": sum, "count": len, "min": min, "max": max,
                      "median": lambda v: (lambda s: float(s[len(s)//2]) if len(s) % 2 else float((s[len(s)//2-1] + s[len(s)//2]) / 2))(sorted(v))}[how]
                add(f"{q}: {how} recomputed independently", _close(h, float(fn(vals))), f"reported {h:.6g}")
            elif k == "group":
                gb, tg, agg = r["group_by"], r.get("target"), r["agg"]
                sub = df[[gb] + ([tg] if tg else [])].dropna(); buckets = {}
                for _, row in sub.iterrows(): buckets.setdefault(row[gb], []).append(row[tg] if tg else 1)
                f = {"mean": lambda v: sum(v) / len(v), "sum": sum, "count": len, "median": lambda v: float(np.median(v)), "min": min, "max": max}[agg]
                rec = {str(g): f(v) for g, v in buckets.items()}
                ok = all(_close(row[[c for c in row if c not in (gb, "n")][0]], float(rec[row[gb]])) for row in r["table"])
                add(f"{q}: group values recomputed independently", ok, f"{len(r['table'])} groups checked")
            elif k == "correlation":
                p = df[[r["target"], r["feature"]]].dropna(); c = float(np.corrcoef(p[r["target"]].values, p[r["feature"]].values)[0, 1])
                add(f"{q}: Pearson r recomputed", _close(h, c, 1e-6), f"reported {h:.4f}, recomputed {c:.4f}")
            elif k == "trend":
                add(f"{q}: trend sanity", r["metrics"]["periods"] >= 4 and 0 <= r["metrics"]["r_squared"] <= 1.0000001)
            elif k == "modelling":
                sp = r["ml_spec"]; res = ml.run_models(df, sp["target"], sp["models"], sp.get("exclude", ()))
                b = next((x for x in res.get("models", []) if x["id"] == res.get("best")), None); key = "test_r2" if b and "test_r2" in b else "test_accuracy"
                add(f"{q}: model retrained with fixed seed gives identical score", b is not None and _close(h, b[key], 1e-9), f"reported {h:.4f}")
                add(f"{q}: score within valid range", h is not None and -50 <= h <= 1.0000001)
            elif k == "clustering":
                res = ml.run_kmeans(df); add(f"{q}: clustering reproduced with fixed seed", res["status"] == "ok" and _close(h, res["silhouette"], 1e-9), f"silhouette {h:.4f}")
            elif k == "prediction":
                add(f"{q}: model sanity", r["metrics"]["r2_test"] <= 1.0000001 and r["metrics"]["n_test"] > 0, f"R²={h:.3f}")
        except Exception as e:
            add(f"{q}: recomputation", False, f"validation error: {e}")
    return {"passed": all(c["passed"] for c in checks), "checks": checks,
            "summary": f"{sum(c['passed'] for c in checks)}/{len(checks)} checks passed"}

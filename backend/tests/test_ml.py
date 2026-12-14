import numpy as np, pandas as pd
from services import ml, analysis

def _df(n=400, seed=1):
    r = np.random.RandomState(seed); x1, x2, noise = r.normal(size=(3, n))
    return pd.DataFrame({"x1": x1, "x2": x2, "junk": r.normal(size=n), "y": 3 * x1 + .5 * x2 + .3 * noise, "seg": np.where(x1 + .2 * noise > 0, "a", "b")})

def test_regression_recovers_known_signal():
    res = ml.run_models(_df(), "y", ["linear_regression", "random_forest", "gradient_boosting"])
    assert res["status"] == "ok" and res["engine"] == "scikit-learn"
    best = next(m for m in res["models"] if m["id"] == res["best"])
    assert best["test_r2"] > .95 and res["importance"][0]["feature"] == "x1" and res["baseline"]["rmse"] > 5 * best["test_rmse"]
    assert res == ml.run_models(_df(), "y", ["linear_regression", "random_forest", "gradient_boosting"])      # deterministic

def test_noise_target_is_reported_weak():
    d = _df(); d["y"] = np.random.RandomState(5).normal(size=len(d)); out = analysis.model_result("q", ml.run_models(d.drop(columns="seg"), "y", ["linear_regression", "random_forest"]), "t")
    assert any("barely beats" in c for c in out["caveats"])

def test_classification_and_leakage_warning():
    c = ml.run_models(_df().drop(columns="y").assign(z=lambda d: d.x1 * 2), "seg", ["linear_regression", "random_forest"])
    assert c["status"] == "ok" and c["task"] == "classification" and next(m for m in c["models"] if m["id"] == c["best"])["test_accuracy"] > .85
    leak = ml.run_models(_df().assign(y2=lambda d: d.y * 2), "y", ["linear_regression"]); assert any("leak" in n for n in leak["notes"])

def test_insufficient_and_kmeans():
    assert ml.run_models(_df(30), "y", ["linear_regression"])["status"] == "insufficient"
    k = ml.run_kmeans(_df().assign(g=lambda d: d.x1 + (np.arange(len(d)) % 2) * 6)); assert k["status"] == "ok" and k["k"] >= 2

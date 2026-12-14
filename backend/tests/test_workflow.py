import hashlib, io, os, sys, pathlib, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import pytest, numpy as np, pandas as pd
from tests.make_sample import make_sample

@pytest.fixture(scope="module")
def client(tmp_path_factory):
    import app as appmod
    return appmod.create_app().test_client()

@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    p = tmp_path_factory.mktemp("d") / "sales.csv"; make_sample(p); return p

QUESTIONS = ["What is the average revenue?", "Which region has the highest average revenue?", "Is marketing_spend correlated with revenue?",
             "What is the revenue trend over time?", "What are the main drivers of revenue?", "What is the customer churn rate?"]

def test_full_flow(client, sample):
    raw = sample.read_bytes(); h0 = hashlib.sha256(raw).hexdigest()
    r = client.post("/api/analyses", data={"file": (io.BytesIO(raw), "sales.csv"), "business_problem": "Grow revenue",
                    "context": "Retail sales 2024", "questions": "\n".join(QUESTIONS)}, content_type="multipart/form-data")
    assert r.status_code == 201, r.json
    a = r.json; aid = a["id"]
    assert a["status"] == "awaiting_approval"
    p = a["data"]["profile"]; assert p["duplicate_rows"] == 6 and p["rows"] == 306
    assert a["data"]["plan"]["cleaning_steps"]
    # nothing cleaned before approval
    assert client.get(f"/api/analyses/{aid}/download/cleaned_csv").status_code == 404
    assert client.get(f"/api/analyses/{aid}/download/preliminary_pdf").data[:4] == b"%PDF"
    assert "cleaned_csv" not in str(a.get("cleaned_path"))
    # invalid approval rejected
    assert client.post(f"/api/analyses/{aid}/approve", json={"approved_ids": ["nope"]}).status_code == 400
    steps = a["data"]["plan"]["cleaning_steps"]
    approved = [s["id"] for s in steps if s["op"] != "cap_outliers_iqr"]   # user rejects outlier capping
    r = client.post(f"/api/analyses/{aid}/approve", json={"approved_ids": approved, "custom_steps": [{"op": "drop_column", "column": "price_text"}],
        "ml": {"enabled": True, "target": "revenue", "models": ["linear_regression", "random_forest", "kmeans"]}}); assert r.status_code == 200, r.json
    d = r.json["data"]; assert r.json["status"] == "awaiting_insights", d.get("error")
    assert client.get(f"/api/analyses/{aid}/download/final_pdf").status_code == 404      # no report before insight approval
    assert any(l["id"] == "c1" and l["status"] == "applied" for l in d["cleaning_log"])
    ml_res = [x for x in d["results"] if x.get("headline_kind") == "modelling" if x["status"] == "ok"]; assert ml_res and ml_res[0]["table"][0]["cv_score"] is not None
    assert any(x["analysis_type"] == "clustering" for x in d["results"])
    # edit insights: grounded text passes, invented number is flagged
    nar = d["narrative"]; nar["items"][0]["insight"] = "Revenue averages 1,281.76 and was 987654.32 last year."
    e = client.put(f"/api/analyses/{aid}/insights", json=nar); assert e.status_code == 200 and e.json["warnings"], e.json
    assert len(e.json["data"]["insight_versions"]) == 2
    rv = client.post(f"/api/analyses/{aid}/insights/revise", json={"instruction": "make Q2 shorter"}); assert rv.status_code == 200 and rv.json["revision"]["changed"]
    assert client.post(f"/api/analyses/{aid}/insights/revise", json={"instruction": "rewrite as a poem"}).json["revision"]["changed"] is False
    ch = client.post(f"/api/analyses/{aid}/chat", json={"question": "Which region has the highest average revenue?"}).json
    rr = {x["question"]: x for x in d["results"]}
    assert rr[QUESTIONS[1]]["metrics"]["best"] in ch["answer"] and ch["sources"]
    assert any("outlier" in c for c in rr[QUESTIONS[1]]["caveats"]) and any("differ" in c for c in rr[QUESTIONS[0]]["caveats"])   # uncapped outlier is flagged
    assert "could not find" in client.post(f"/api/analyses/{aid}/chat", json={"question": "zebra giraffe"}).json["answer"]
    r = client.post(f"/api/analyses/{aid}/insights/approve"); assert r.json["status"] == "completed", r.json["data"].get("error")
    d = r.json["data"]
    assert client.put(f"/api/analyses/{aid}/insights", json=nar).status_code == 409   # locked after approval
    sv = client.post(f"/api/analyses/{aid}/save", json={"name": "Sales run"}); assert sv.json["data"]["saved_name"] == "Sales run"
    assert any(x["saved_name"] == "Sales run" for x in client.get("/api/reports").json)
    assert d["rows_cleaned"] == 300 and d["rows_original"] == 306
    assert any(l["status"] == "rejected" for l in d["cleaning_log"])
    # results are real: compare to independent pandas calc on cleaned csv
    cleaned = pd.read_csv(__import__("io").BytesIO(client.get(f"/api/analyses/{aid}/download/cleaned_csv").data))
    res = {x["question"]: x for x in d["results"]}
    assert abs(res[QUESTIONS[0]]["headline"] - cleaned["revenue"].mean()) < 1e-6
    g = cleaned.groupby("region")["revenue"].mean(); assert res[QUESTIONS[1]]["metrics"]["best"] == g.idxmax()
    assert abs(res[QUESTIONS[2]]["headline"] - cleaned[["marketing_spend", "revenue"]].corr().iloc[0, 1]) < 1e-9
    assert res[QUESTIONS[3]]["status"] == "ok" and res[QUESTIONS[4]]["analysis_type"] == "prediction" and res[QUESTIONS[4]]["status"] == "ok"
    assert "95% CI" in res[QUESTIONS[2]]["answer"] and "95% CI" in res[QUESTIONS[0]]["answer"] and "eta squared" in res[QUESTIONS[1]]["answer"]
    assert res[QUESTIONS[5]]["status"] == "insufficient"      # unanswerable question handled explicitly
    assert d["validation"]["passed"], [c for c in d["validation"]["checks"] if not c["passed"]]
    assert client.get(f"/api/analyses/{aid}/download/final_pdf").data[:4] == b"%PDF"
    assert client.get(f"/api/analyses/{aid}/download/cleaned_xlsx").status_code == 200
    import zipfile; names = zipfile.ZipFile(io.BytesIO(client.get(f"/api/analyses/{aid}/download/package").data)).namelist()
    assert {"final_report.pdf", "cleaned_data.csv", "cleaned_data.xlsx"} <= set(names) and any(n.startswith("charts/") for n in names)
    assert client.get(f"/api/analyses/{aid}/download/charts_zip").status_code == 200
    assert d["figures"]
    # second approval refused; original untouched
    assert client.post(f"/api/analyses/{aid}/approve", json={"approved_ids": []}).status_code == 409
    orig = next(pathlib.Path(os.environ["STORAGE_DIR"], aid).glob("original.*")).read_bytes()
    assert hashlib.sha256(orig).hexdigest() == h0

def test_rejects_bad_input(client):
    assert client.post("/api/analyses", data={"business_problem": "x", "questions": "q"}).status_code == 400
    r = client.post("/api/analyses", data={"file": (io.BytesIO(b"x"), "a.exe"), "business_problem": "x", "questions": "q"}, content_type="multipart/form-data")
    assert r.status_code == 400
    r = client.post("/api/analyses", data={"file": (io.BytesIO(b"a,b\n"), "a.csv"), "business_problem": "xyz", "questions": "q"}, content_type="multipart/form-data")
    assert r.status_code == 201 and r.json["status"] == "failed"   # empty dataset reported explicitly

def test_invalid_custom_step_and_state_guards(client, sample):
    r = client.post("/api/analyses", data={"file": (io.BytesIO(sample.read_bytes()), "s.csv"), "business_problem": "Understand revenue", "questions": "What is the average revenue?"}, content_type="multipart/form-data")
    aid = r.json["id"]
    assert client.post(f"/api/analyses/{aid}/approve", json={"approved_ids": [], "custom_steps": [{"op": "os_system", "column": "revenue"}]}).status_code == 400
    assert client.post(f"/api/analyses/{aid}/approve", json={"approved_ids": [], "custom_steps": [{"op": "drop_column", "column": "nope"}]}).status_code == 400
    assert client.post(f"/api/analyses/{aid}/insights/approve").status_code == 409
    assert client.post(f"/api/analyses/{aid}/chat", json={"question": "hello there"}).status_code == 409

def test_reject_all_cleaning_keeps_data(client, sample):
    r = client.post("/api/analyses", data={"file": (io.BytesIO(sample.read_bytes()), "s.csv"), "business_problem": "Understand revenue", "questions": "What is the average revenue?"}, content_type="multipart/form-data")
    aid = r.json["id"]; r = client.post(f"/api/analyses/{aid}/approve", json={"approved_ids": []})
    assert r.json["status"] == "awaiting_insights" and r.json["data"]["rows_cleaned"] == 306 and all(l["status"] == "rejected" for l in r.json["data"]["cleaning_log"])

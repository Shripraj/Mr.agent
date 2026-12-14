import io, os, sys, pathlib, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import pandas as pd
from schemas import Understanding, QuestionMapping, Narrative, InsightText
from services import llm, profiling
from tests.make_sample import make_sample

def _prof(tmp_path):
    p = tmp_path / "s.csv"; make_sample(p); return profiling.profile(profiling.load_dataframe(p))

def test_llm_mapping_with_hallucinated_column_is_repaired(monkeypatch, tmp_path):
    prof = _prof(tmp_path); q = "What is the average revenue?"
    bad = Understanding(objective="o", mappings=[QuestionMapping(question=q, analysis_type="aggregate", target="made_up_col")])
    monkeypatch.setattr(llm, "groq_json", lambda *a, **k: bad)
    u, src = llm.understand({"business_problem": "x", "context": "", "questions": [q]}, prof)
    assert src == "groq" and u.mappings[0].target == "revenue"

def test_narrative_with_fabricated_numbers_rejected(monkeypatch):
    r = {"question": "Q", "status": "ok", "answer": "Mean is 100.00.", "evidence_summary": "mean 100.00", "metrics": {"mean": 100.0}, "caveats": [], "default_recommendation": "r"}
    fake = Narrative(executive_summary="Revenue grew 4,321%.", items=[InsightText(question="Q", answer="Mean is 999.99", insight="i", recommendation="r")])
    monkeypatch.setattr(llm, "groq_json", lambda *a, **k: fake)
    n, src = llm.narrate({"business_problem": "b", "context": ""}, [r])
    assert n.items[0].answer == "Mean is 100.00." and "4,321" not in n.executive_summary

def test_narrative_grounded_numbers_accepted(monkeypatch):
    r = {"question": "Q", "status": "ok", "answer": "Mean is 100.00.", "evidence_summary": "e", "metrics": {"mean": 100.0}, "caveats": [], "default_recommendation": "r"}
    ok = Narrative(executive_summary="Average is 100.", items=[InsightText(question="Q", answer="Average of 100.0 observed", insight="i", recommendation="r")])
    monkeypatch.setattr(llm, "groq_json", lambda *a, **k: ok)
    n, _ = llm.narrate({"business_problem": "b", "context": ""}, [r]); assert n.items[0].answer.startswith("Average of 100.0")

def test_excel_upload_and_native_dates(tmp_path):
    import app as appmod
    df = make_sample(tmp_path / "s.csv"); df["order_date"] = pd.to_datetime(df["order_date"]); x = tmp_path / "s.xlsx"; df.to_excel(x, index=False)
    c = appmod.create_app().test_client()
    r = c.post("/api/analyses", data={"file": (open(x, "rb"), "s.xlsx"), "business_problem": "Revenue", "questions": "What is the revenue trend over time?"}, content_type="multipart/form-data").json
    assert r["status"] == "awaiting_approval"
    r = c.post(f"/api/analyses/{r['id']}/approve", json={"approved_ids": [s["id"] for s in r["data"]["plan"]["cleaning_steps"]]}).json
    assert r["status"] == "awaiting_insights" and r["data"]["results"][0]["status"] == "ok" and r["data"]["results"][0]["analysis_type"] == "trend"
    assert c.post(f"/api/analyses/{r['id']}/insights/approve").json["status"] == "completed"

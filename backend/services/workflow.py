"""LangGraph orchestration. The graph pauses (interrupt_before) before the 'clean' node so that no
cleaning happens without explicit user approval. State is checkpointed in SQLite."""
import hashlib, json, sqlite3, traceback
from pathlib import Path
from typing import TypedDict, Optional
import pandas as pd
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite import SqliteSaver
import db, config
from schemas import Plan
from services import profiling, llm, planner, cleaning, analysis, validation, charts, reports, ml, insights

class S(TypedDict, total=False):
    analysis_id: str
    approved_ids: list
    error: Optional[str]

def _sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def out_dir(aid): d = config.STORAGE / aid; (d / "charts").mkdir(parents=True, exist_ok=True); return d

def safe(name, status_on_fail="failed"):
    def deco(fn):
        def run(state):
            try: return fn(state) or {}
            except Exception as e:
                traceback.print_exc(); db.log(state["analysis_id"], "error", f"{name}: {e}")
                db.update(state["analysis_id"], status=status_on_fail, error=f"{name} failed: {e}"); return {"error": str(e)}
        run.__name__ = name; return run
    return deco

@safe("profile")
def n_profile(st):
    a = db.get(st["analysis_id"]); df = profiling.load_dataframe(a["original_path"])
    if df.empty or len(df.columns) == 0: raise ValueError("The uploaded dataset is empty.")
    db.update(a["id"], status="profiling", profile=profiling.profile(df), original_sha256=_sha(a["original_path"])); db.log(a["id"], "profile", f"{len(df)} rows profiled")

@safe("understand")
def n_understand(st):
    a = db.get(st["analysis_id"]); und, src = llm.understand(a["brief"], a["data"]["profile"])
    db.update(a["id"], understanding=und.model_dump(), understanding_source=src); db.log(a["id"], "understand", f"mapping via {src}")

@safe("plan")
def n_plan(st):
    a = db.get(st["analysis_id"]); from schemas import Understanding
    plan = planner.build_plan(a["data"]["profile"], Understanding(**a["data"]["understanding"]))
    db.update(a["id"], plan=plan.model_dump())

@safe("prelim_report")
def n_prelim(st):
    a = db.get(st["analysis_id"]); reports.preliminary_report(out_dir(a["id"]) / "preliminary_report.pdf", a)
    db.update(a["id"], status="awaiting_approval"); db.log(a["id"], "report", "preliminary report generated; waiting for approval")

@safe("clean")
def n_clean(st):
    a = db.get(st["analysis_id"]); db.update(a["id"], status="cleaning")
    df = profiling.load_dataframe(a["original_path"]); steps = a["data"]["plan"]["cleaning_steps"]
    cleaned, logs = cleaning.apply_steps(df, steps, set(st.get("approved_ids", [])))
    p = out_dir(a["id"]) / "cleaned.csv"; cleaned.to_csv(p, index=False)
    cleaned.to_excel(out_dir(a["id"]) / "cleaned.xlsx", index=False)
    db.update(a["id"], cleaned_path=str(p), cleaning_log=logs, rows_original=len(df), rows_cleaned=len(cleaned), approved_ids=st.get("approved_ids", []))
    for l in logs: db.log(a["id"], "clean", f"{l['id']} {l['op']} {l.get('column')}: {l['status']} - {l['detail']}")

@safe("analyze")
def n_analyze(st):
    from schemas import QuestionMapping
    a = db.get(st["analysis_id"]); db.update(a["id"], status="analyzing")
    df = profiling.load_dataframe(a["cleaned_path"])
    for l in a["data"]["cleaning_log"]:   # CSV round trip loses dtype: restore dates that were approved for parsing
        if l["op"] == "parse_dates" and l["status"] == "applied" and l["column"] in df: df[l["column"]] = pd.to_datetime(df[l["column"]], errors="coerce")
    for cp in a["data"]["profile"]["column_profiles"]:
        if cp["kind"] == "datetime" and cp["name"] in df: df[cp["name"]] = pd.to_datetime(df[cp["name"]], errors="coerce")
    eda = analysis.eda(df)
    cfg = a["data"].get("ml_config") or {}
    supervised = [m for m in cfg.get("models", []) if m != "kmeans"] if cfg.get("enabled") else []
    ctx = {"models": supervised or None}
    maps = [QuestionMapping(**m) for m in a["data"]["understanding"]["mappings"]]
    results = [analysis.run_question(m, df, i, ctx) for i, m in enumerate(maps)]
    if cfg.get("enabled") and cfg.get("target") and supervised and (cfg["target"], tuple(supervised)) not in ctx.get("cache", {}):
        res = ml.run_models(df, cfg["target"], supervised)
        results.append(analysis.model_result(f"Predictive modelling: {cfg['target']}", res, "ml"))
    if cfg.get("enabled") and "kmeans" in cfg.get("models", []): results.append(analysis.cluster_result(df))
    figs = {sp["id"]: charts.to_plotly(sp) for sp in [r["chart"] for r in results if r.get("chart")] + eda["charts"]}
    db.update(a["id"], eda=eda, results=results, figures=figs)
    v = validation.validate(results, df, a["data"]["original_sha256"], _sha(a["original_path"]), a["data"]["rows_original"])
    db.update(a["id"], validation=v)

@safe("narrate")
def n_narrate(st):
    a = db.get(st["analysis_id"]); n, src = llm.narrate(a["brief"], a["data"]["results"])
    db.update(a["id"], narrative_source=src, insight_versions=[]); insights.add_version(a["id"], n.model_dump(), "initial")
    db.update(a["id"], status="awaiting_insights"); db.log(a["id"], "insights", "waiting for insight approval")

@safe("final_report")
def n_final(st):
    a = db.get(st["analysis_id"]); d = a["data"]; od = out_dir(a["id"]); pngs, figs = {}, {}
    specs = [r["chart"] for r in d["results"] if r["chart"]] + d["eda"]["charts"]
    for sp in specs:
        pngs[sp["id"]] = charts.to_png(sp, od / "charts" / f"{sp['id']}.png"); figs[sp["id"]] = charts.to_plotly(sp)
    db.update(a["id"], figures=figs)
    reports.final_report(od / "final_report.pdf", db.get(a["id"]), pngs)
    db.update(a["id"], status="completed"); db.log(a["id"], "report", "final report generated")

def _route(nxt): return lambda st: END if st.get("error") else nxt

def build_graph():
    g = StateGraph(S)
    order = [("profile", n_profile), ("understand", n_understand), ("plan", n_plan), ("prelim_report", n_prelim),
             ("clean", n_clean), ("analyze", n_analyze), ("narrate", n_narrate), ("final_report", n_final)]
    for name, fn in order: g.add_node(name, fn)
    g.set_entry_point("profile")
    for (a, _), (b, _) in zip(order, order[1:]): g.add_conditional_edges(a, _route(b), {b: b, END: END})
    g.add_edge("final_report", END)
    conn = sqlite3.connect(str(config.STORAGE / "checkpoints.db"), check_same_thread=False)
    return g.compile(checkpointer=SqliteSaver(conn), interrupt_before=["clean", "final_report"])

_graph = None
def graph():
    global _graph
    if _graph is None: _graph = build_graph()
    return _graph

def start(aid):
    graph().invoke({"analysis_id": aid}, {"configurable": {"thread_id": aid}})

def approve_insights(aid):
    cfg = {"configurable": {"thread_id": aid}}
    if "final_report" not in (graph().get_state(cfg).next or ()): raise ValueError("Insights are not awaiting approval.")
    graph().invoke(None, cfg)

def approve(aid, approved_ids):
    cfg = {"configurable": {"thread_id": aid}}
    snap = graph().get_state(cfg)
    if "clean" not in (snap.next or ()): raise ValueError("Analysis is not awaiting approval.")
    graph().update_state(cfg, {"approved_ids": list(approved_ids)})
    graph().invoke(None, cfg)

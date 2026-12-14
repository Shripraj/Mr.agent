import datetime as dt
import db
from schemas import Narrative
from services import llm

def _now(): return dt.datetime.now(dt.timezone.utc).isoformat()

def add_version(aid, narrative: dict, source: str, note: str = ""):
    a = db.get(aid); vs = a["data"].get("insight_versions", [])
    vs.append({"version": len(vs) + 1, "source": source, "note": note, "created_at": _now(), "narrative": narrative})
    db.update(aid, narrative=narrative, insight_versions=vs)

def warnings(a: dict, narr: Narrative) -> list[dict]:
    facts = set(); llm._numbers([{k: r.get(k) for k in ("answer", "evidence_summary", "metrics", "table")} for r in a["data"]["results"]], facts)
    return [{"question": it.question, "field": f} for it in narr.items for f in ("answer", "insight", "recommendation") if not llm._grounded(getattr(it, f), facts)]

def apply_edit(aid: str, payload: dict, source="edit", note=""):
    a = db.get(aid); narr = Narrative.model_validate(payload)
    if [i.question for i in narr.items] != [r["question"] for r in a["data"]["results"]]: raise ValueError("Insights must keep the same questions in the same order.")
    add_version(aid, narr.model_dump(), source, note)
    return warnings(a, narr)

def revise(aid: str, instruction: str) -> dict:
    a = db.get(aid); cur = Narrative.model_validate(a["data"]["narrative"])
    out = llm.revise_narrative(instruction, cur, a["data"]["results"])
    if out["changed"]: add_version(aid, out["narrative"].model_dump(), "revision", instruction)
    return {"changed": out["changed"], "message": out["message"], "source": out["source"]}

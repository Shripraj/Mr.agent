"""Groq LLM wrapper. The LLM only produces *structured JSON* validated by Pydantic; it never
produces code that is executed. Every LLM output is checked against real dataset columns /
computed numbers and falls back to deterministic logic if invalid or if no key is configured."""
import json, re, logging, difflib
from pydantic import ValidationError
import config
from schemas import Understanding, QuestionMapping, Narrative, InsightText

log = logging.getLogger(__name__)

class LLMUnavailable(Exception): pass

def groq_json(system: str, user: str, model_cls, retries=1):
    if not config.GROQ_API_KEY:
        raise LLMUnavailable("GROQ_API_KEY not set")
    from groq import Groq
    client = Groq(api_key=config.GROQ_API_KEY)
    schema = json.dumps(model_cls.model_json_schema())
    msgs = [{"role": "system", "content": system + "\nRespond with ONLY a JSON object matching this JSON schema:\n" + schema},
            {"role": "user", "content": user}]
    last = None
    for _ in range(retries + 1):
        try:
            r = client.chat.completions.create(model=config.GROQ_MODEL, messages=msgs, temperature=0.1,
                                               response_format={"type": "json_object"})
            return model_cls.model_validate_json(r.choices[0].message.content)
        except ValidationError as e:
            last = e
            msgs.append({"role": "user", "content": f"Your JSON failed validation: {e.errors()[:3]}. Return corrected JSON only."})
        except Exception as e:
            raise LLMUnavailable(str(e))
    raise LLMUnavailable(f"invalid structured output: {last}")

# ------------------------------------------------------------------ understanding
def _norm(s): return re.sub(r"[^a-z0-9 ]", " ", str(s).lower().replace("_", " ")).split()

def _find_cols(question, profile):
    qt = set(_norm(question)); stem = lambda w: w[:-1] if w.endswith("s") and len(w) > 3 else w
    qs = {stem(w) for w in qt}
    found = []
    for c in profile["column_profiles"]:
        toks = {stem(w) for w in _norm(c["name"])}
        close = all(difflib.get_close_matches(t, list(qs), n=1, cutoff=.84) for t in toks) if toks and all(len(t) > 4 for t in toks) else False
        if toks and (toks <= qs or close or (len(toks) > 1 and len(toks & qs) >= len(toks) - 1 and toks & qs)):
            found.append(c)
    return found

def heuristic_mapping(question, profile) -> QuestionMapping:
    q = question.lower(); cp = profile["column_profiles"]
    kinds = lambda c: "numeric" if c["kind"] in ("numeric", "numeric_text") else ("datetime" if c["kind"] in ("datetime", "date_text") else "cat")
    mentioned = _find_cols(question, profile)
    pos = lambda c: min([q.find(w) for w in _norm(c["name"]) if q.find(w) >= 0] or [10**6])
    mentioned.sort(key=pos)   # order columns by where they appear in the question
    nums = [c["name"] for c in mentioned if kinds(c) == "numeric"]
    cats = [c["name"] for c in mentioned if kinds(c) == "cat" and 1 < c["unique"] <= 50]
    dates = [c["name"] for c in cp if kinds(c) == "datetime"]
    has = lambda *ws: any(w in q for w in ws)
    agg = ("mean" if has("average", "mean", "avg") else "median" if has("median") else "sum" if has("total", "sum of", "overall") else
           "count" if has("how many", "count", "number of") else "max" if has("maximum", "max ") else "min" if has("minimum", "min ") else "mean")
    base = dict(question=question, columns=[c["name"] for c in mentioned], agg=agg)
    target = nums[0] if nums else None
    if has("predict", "forecast", "drivers", "driver", "factors", "what influences", "what affects"):
        if target: return QuestionMapping(**base, analysis_type="prediction", target=target, rationale="Question asks about drivers/prediction of a numeric measure.")
    if has("correlat", "relationship", "related", "associat", "affect", "impact", "influence") and (len(nums) >= 2 or target):
        return QuestionMapping(**base, analysis_type="correlation", target=target, features=nums[1:2], rationale="Question asks about association between numeric variables.")
    if has("trend", "over time", "monthly", "yearly", "growth", "seasonal", "per month", "by month", "by year", "declin", "increas") and dates and target:
        return QuestionMapping(**base, analysis_type="trend", target=target, time_column=dates[0], rationale="Question asks about change over time.")
    if cats and (target or agg == "count"):
        t = "top_n" if has("top ", "rank", "leaderboard") else "group_compare"
        return QuestionMapping(**base, analysis_type=t, target=target, group_by=cats[0], rationale="Question compares a measure across categories.")
    if has("distribution", "spread", "outlier", "range") and target:
        return QuestionMapping(**base, analysis_type="distribution", target=target, rationale="Question asks about distribution.")
    if target:
        return QuestionMapping(**base, analysis_type="aggregate", target=target, rationale="Question asks for a summary statistic of a numeric measure.")
    return QuestionMapping(**base, analysis_type="missing_info",
                           rationale="Could not map this question to specific dataset columns. Rephrase using column names.")

def _valid_mapping(m: QuestionMapping, names: set) -> bool:
    refs = [x for x in [m.target, m.group_by, m.time_column, *m.features, *m.columns] if x]
    return all(r in names for r in refs)

def understand(brief: dict, profile: dict) -> tuple[Understanding, str]:
    names = {c["name"] for c in profile["column_profiles"]}
    cols = [{k: c[k] for k in ("name", "kind", "unique", "missing_pct", "min", "max", "top_values") if k in c} for c in profile["column_profiles"]]
    try:
        sys = ("You are a senior data analyst. Map each business question to the dataset columns and choose one "
               "analysis_type. Use ONLY the exact column names provided. If a question cannot be answered with the "
               "available columns use analysis_type 'missing_info'. Do not invent columns.")
        usr = json.dumps({"business_problem": brief["business_problem"], "context": brief["context"],
                          "questions": brief["questions"], "columns": cols, "rows": profile["rows"]})
        u = groq_json(sys, usr, Understanding)
        # keep only valid mappings in the original question order; heuristically repair invalid ones
        by_q = {m.question: m for m in u.mappings}
        fixed = []
        for q in brief["questions"]:
            m = by_q.get(q)
            fixed.append(m if m and _valid_mapping(m, names) else heuristic_mapping(q, profile))
        u.mappings = fixed
        return u, "groq"
    except LLMUnavailable as e:
        log.info("LLM unavailable (%s); using heuristic mapping", e)
    maps = [heuristic_mapping(q, profile) for q in brief["questions"]]
    return Understanding(objective=brief["business_problem"],
                         key_metrics=sorted({m.target for m in maps if m.target}),
                         assumptions=["Rule-based mapping used (no LLM available); review mappings."], mappings=maps), "heuristic"

# ------------------------------------------------------------------ narrative
NUM = re.compile(r"-?\d[\d,]*\.?\d*")
def _numbers(obj, out):
    if isinstance(obj, bool): return
    if isinstance(obj, (int, float)): out.add(float(obj))
    elif isinstance(obj, dict): [_numbers(v, out) for v in obj.values()]
    elif isinstance(obj, (list, tuple)): [_numbers(v, out) for v in obj]
    elif isinstance(obj, str): [out.add(float(x.replace(",", ""))) for x in NUM.findall(obj) if x.replace(",", "").replace(".", "", 1).replace("-", "", 1).isdigit()]

def _grounded(text: str, facts: set) -> bool:
    """Every number the LLM writes must be traceable to a computed value (within rounding)."""
    for m in NUM.findall(text):
        try: v = float(m.replace(",", ""))
        except ValueError: continue
        if abs(v) < 10 and v == int(v): continue   # tiny ordinals ("top 3")
        ok = any(abs(v - f) <= max(0.011, abs(f) * 0.006) or abs(v - f * 100) <= 0.06 or abs(v - round(f)) < 0.51 and abs(f) >= 100
                 for f in facts)
        if not ok: return False
    return True

def _first(t): return re.split(r"(?<=[.!?])\s", t.strip(), maxsplit=1)[0]

def template_item(r: dict) -> InsightText:
    ev, ans = r["evidence_summary"].strip(), r["answer"].strip()
    insight = ev if ev != ans else (" ".join(r["caveats"]) if r["caveats"] else "No caveats were identified for this result.")
    return InsightText(question=r["question"], answer=ans, insight=insight, recommendation=r["default_recommendation"])

def template_summary(brief: dict, results: list[dict]) -> str:
    ok = [r for r in results if r["status"] == "ok"]; bad = len(results) - len(ok)
    s = f"This report addresses the following business problem: {brief['business_problem'].rstrip('.')}. {len(ok)} of {len(results)} questions could be answered from the data."
    if ok: s += " Main findings: " + " ".join(_first(r["answer"]) for r in ok[:3])
    if bad: s += f" {bad} question{'s' if bad > 1 else ''} could not be answered reliably; the reasons are given in the report."
    return s

def narrate(brief: dict, results: list[dict]) -> tuple[Narrative, str]:
    base = [template_item(r) for r in results]
    summary = template_summary(brief, results)
    try:
        slim = [{k: r[k] for k in ("question", "status", "answer", "evidence_summary", "metrics", "caveats")} for r in results]
        sys = ("You are a business analyst writing for executives. For each result write a concise answer, an insight and a "
               "practical recommendation. Use ONLY numbers present in the provided results; never invent figures. Be "
               "candid about caveats and weak evidence. Keep one item per question, in order.")
        n = groq_json(sys, json.dumps({"business_problem": brief["business_problem"], "context": brief["context"], "results": slim}, default=str), Narrative)
        facts = set(); _numbers(slim, facts)
        items = []
        for i, r in enumerate(results):
            cand = next((x for x in n.items if x.question == r["question"]), None)
            if cand and r["status"] == "ok" and all(_grounded(t, facts) for t in (cand.answer, cand.insight, cand.recommendation)):
                items.append(cand)
            else: items.append(base[i])
        es = n.executive_summary if _grounded(n.executive_summary, facts) else summary
        return Narrative(executive_summary=es, items=items), "groq"
    except LLMUnavailable:
        return Narrative(executive_summary=summary, items=base), "template"


# ------------------------------------------------------------------ free text, revision, chat
def groq_text(system: str, user: str, max_tokens=700) -> str:
    if not config.GROQ_API_KEY: raise LLMUnavailable("GROQ_API_KEY not set")
    from groq import Groq
    try:
        r = Groq(api_key=config.GROQ_API_KEY).chat.completions.create(model=config.GROQ_MODEL, temperature=0.1, max_tokens=max_tokens,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
        return r.choices[0].message.content.strip()
    except Exception as e:
        raise LLMUnavailable(str(e))

def revise_narrative(instruction: str, narr: Narrative, results: list[dict]) -> dict:
    """Apply a user instruction to the insights. Returns {narrative, source, changed, message}."""
    low = instruction.lower()
    scope = {int(x) - 1 for x in re.findall(r"\bq(\d+)\b", low)}
    idxs = [i for i in range(len(narr.items)) if not scope or i in scope]
    facts = set(); _numbers([{k: r.get(k) for k in ("answer", "evidence_summary", "metrics", "table")} for r in results], facts)
    new = narr.model_copy(deep=True); msgs = []
    try:
        sys = ("You revise an analyst's written insights according to the user's instruction. Edit ONLY the items given. "
               "Use ONLY numbers present in the results or in the existing text; never invent figures. Keep each item's 'question' unchanged.")
        out = groq_json(sys, json.dumps({"instruction": instruction, "items": [narr.items[i].model_dump() for i in idxs],
                                         "results": [{k: results[i].get(k) for k in ("question", "answer", "evidence_summary", "metrics", "caveats")} for i in idxs]}, default=str), Narrative)
        for i in idxs:
            cand = next((x for x in out.items if x.question == narr.items[i].question), None)
            if not cand: continue
            old_facts = set(facts); _numbers(narr.items[i].model_dump(), old_facts)
            if all(_grounded(t, old_facts) for t in (cand.answer, cand.insight, cand.recommendation)): new.items[i] = cand
            else: msgs.append(f"Q{i+1} kept as it was: the rewrite contained numbers that could not be verified.")
        if "summary" in low and _grounded(out.executive_summary, facts): new.executive_summary = out.executive_summary
        changed = new != narr
        return {"narrative": new, "source": "groq", "changed": changed, "message": " ".join(msgs) or ("Changes applied." if changed else "No change was needed.")}
    except LLMUnavailable:
        pass
    first = lambda t: (re.split(r"(?<=[.!?])\s", t.strip(), maxsplit=1)[0])
    if any(w in low for w in ("shorter", "concise", "brief", "shorten", "trim")):
        for i in idxs: it = new.items[i]; it.answer, it.insight, it.recommendation = first(it.answer), first(it.insight), first(it.recommendation)
        return {"narrative": new, "source": "rules", "changed": new != narr, "message": "Shortened to the first sentence of each field."}
    if any(w in low for w in ("detail", "expand", "elaborate", "more")):
        for i in idxs:
            r = results[i]; extra = " ".join([r["evidence_summary"]] + r["caveats"][:2]).strip()
            if extra and extra not in new.items[i].insight: new.items[i].insight = (new.items[i].insight + " " + extra).strip()
        return {"narrative": new, "source": "rules", "changed": new != narr, "message": "Added the supporting evidence and caveats."}
    return {"narrative": narr, "source": "none", "changed": False,
            "message": "That kind of rewrite is not available right now. You can edit the text directly, or ask for 'shorter' or 'more detail' (optionally for one question, e.g. Q2)."}

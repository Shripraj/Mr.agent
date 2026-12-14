"""Retrieval-augmented chat over the analysis artefacts (BM25 retrieval; Groq generation when available).
The assistant may only answer from retrieved chunks and every number it states must appear in them."""
import json, math, re
from collections import Counter
from services import llm

TOK = re.compile(r"[a-z0-9_.]+")
STOP = {"the", "a", "an", "of", "is", "are", "to", "in", "and", "for", "on", "what", "which", "why", "how", "does", "do", "did", "was", "were", "it", "this", "that", "me", "my", "about", "with", "be", "by", "as", "at", "or"}
tok = lambda t: [w.strip(".") for w in TOK.findall(t.lower()) if w.strip(".") and w not in STOP]

def build_chunks(a: dict) -> list[dict]:
    d, b, ch = a["data"], a["brief"], []
    add = lambda src, title, text: ch.append({"source": src, "title": title, "text": text})
    add("Brief", "Business problem", f"Business problem: {b['business_problem']}. Context: {b['context']}. Questions: " + " | ".join(b["questions"]))
    p = d.get("profile")
    if p:
        add("Dataset profile", "Overview", f"The dataset has {p['rows']} rows and {p['columns']} columns, {p['duplicate_rows']} duplicate rows and {p['total_missing']} missing cells.")
        for c in p["column_profiles"]:
            t = f"Column {c['name']} ({c['kind']}): {c['missing']} missing ({c['missing_pct']}%), {c['unique']} unique values."
            if c.get("mean") is not None: t += f" Mean {c['mean']:.4g}, median {c['median']:.4g}, min {c['min']:.4g}, max {c['max']:.4g}, {c.get('outliers', 0)} outliers."
            if c.get("top_values"): t += " Most common: " + ", ".join(f"{k} ({v})" for k, v in c["top_values"].items()) + "."
            add("Dataset profile", c["name"], t)
    for l in d.get("cleaning_log", []):
        add("Cleaning log", f"{l['op']} {l.get('column') or ''}".strip(), f"Cleaning step {l['id']}: {l['op']} on {l.get('column') or 'the dataset'} was {l['status']}. {l['detail']}. Reason: {l['reason']}")
    for i, r in enumerate(d.get("results", []), 1):
        add("Analysis results", f"Q{i}: {r['question']}", f"Question: {r['question']} Answer: {r['answer']} Evidence: {r['evidence_summary']} Caveats: {' '.join(r['caveats'])} Metrics: {json.dumps(r['metrics'], default=str)} Table: {json.dumps(r['table'][:8], default=str)}")
    n = d.get("narrative")
    if n:
        add("Insights", "Executive summary", n["executive_summary"])
        for i, it in enumerate(n["items"], 1): add("Insights", f"Q{i} insight", f"{it['question']} Answer: {it['answer']} Insight: {it['insight']} Recommendation: {it['recommendation']}")
    if d.get("validation"): add("Validation", "Checks", d["validation"]["summary"] + ". " + " ".join(f"{'PASS' if c['passed'] else 'FAIL'}: {c['check']}." for c in d["validation"]["checks"]))
    return ch

def retrieve(query, chunks, k=5):
    docs = [tok(c["title"] + " " + c["text"]) for c in chunks]; N = len(docs)
    if not N: return []
    avg = sum(map(len, docs)) / N or 1; df = Counter(w for d in docs for w in set(d)); q = tok(query); out = []
    for c, d in zip(chunks, docs):
        tf, sc = Counter(d), 0.0
        for w in q:
            if w in tf: sc += math.log(1 + (N - df[w] + .5) / (df[w] + .5)) * tf[w] * 2.5 / (tf[w] + 1.5 * (.25 + .75 * len(d) / avg))
        out.append({**c, "score": sc})
    return sorted([o for o in out if o["score"] > 0], key=lambda o: -o["score"])[:k]

def answer(question: str, a: dict, sources=None) -> dict:
    chunks = [c for c in build_chunks(a) if not sources or c["source"] in sources]
    hits = retrieve(question, chunks)
    if not hits: return {"answer": "I could not find that in your analysis results.", "sources": [], "mode": "none"}
    ctx = "\n".join(f"[{i+1}] ({h['source']} - {h['title']}) {h['text']}" for i, h in enumerate(hits))
    src = [{"source": h["source"], "title": h["title"]} for h in hits[:3]]
    try:
        txt = llm.groq_text("You answer questions about a data analysis using ONLY the numbered context. If the answer is not in the context, say you cannot find it. "
                            "Never invent numbers. Be concise (max 4 sentences).", f"Context:\n{ctx}\n\nQuestion: {question}")
        facts = set(); llm._numbers(ctx, facts)
        if llm._grounded(txt, facts): return {"answer": txt, "sources": src, "mode": "groq"}
    except llm.LLMUnavailable:
        pass
    top = hits[0]; body = top["text"]
    if top["source"] == "Analysis results" and "Answer:" in body: body = body.split("Answer:", 1)[1].split(" Evidence:", 1)[0].strip()
    return {"answer": body[:500], "sources": src[:2], "mode": "extractive"}

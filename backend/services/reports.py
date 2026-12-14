import datetime as dt
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, KeepTogether

SS = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=SS["Heading1"], textColor=colors.HexColor("#1e3a8a"), spaceAfter=8)
H2 = ParagraphStyle("H2", parent=SS["Heading2"], textColor=colors.HexColor("#1e40af"), spaceBefore=10)
B = ParagraphStyle("B", parent=SS["BodyText"], leading=14)
SM = ParagraphStyle("SM", parent=B, fontSize=8, leading=10)
P = lambda t, s=B: Paragraph(escape(str(t)), s)

def _table(rows, widths=None, header=True):
    cell = [[Paragraph(escape(str(c)), SM) for c in r] for r in rows]
    t = Table(cell, colWidths=widths, repeatRows=1 if header else 0)
    st = [("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#cbd5e1")), ("VALIGN", (0, 0), (-1, -1), "TOP")]
    if header: st.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dbeafe")))
    t.setStyle(TableStyle(st)); return t

def _footer(label):
    def draw(c, d):
        c.saveState(); c.setFont("Helvetica", 8); c.setFillColor(colors.grey)
        c.drawString(2 * cm, 1.2 * cm, label); c.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {d.page}"); c.restoreState()
    return draw

def _doc(path): return SimpleDocTemplate(str(path), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm)

def _profile_section(prof, story):
    story += [P("Data Profile", H2), P(f"{prof['rows']:,} rows × {prof['columns']} columns; {prof['duplicate_rows']} duplicate rows; {prof['total_missing']:,} missing cells.")]
    rows = [["Column", "Type", "Missing", "Unique", "Mean", "Min", "Max", "Outliers"]]
    g = lambda c, k: "" if c.get(k) is None else f"{c[k]:,.4g}"
    for c in prof["column_profiles"]:
        rows.append([c["name"], c["kind"], f"{c['missing']} ({c['missing_pct']}%)", c["unique"], g(c, "mean"), g(c, "min"), g(c, "max"), c.get("outliers", "")])
    story.append(_table(rows, [3.6*cm, 2.4*cm, 2.4*cm, 1.5*cm, 1.8*cm, 1.8*cm, 1.8*cm, 1.5*cm]))

def preliminary_report(path: Path, a: dict):
    d = a["data"]; brief = a["brief"]; und = d["understanding"]; plan = d["plan"]
    s = [P("Preliminary Data Analysis Report", H1), P(f"File: {a['original_filename']}   |   Status: awaiting cleaning approval", SM), Spacer(1, 8),
         P("Business Problem", H2), P(brief["business_problem"]), P("Context", H2), P(brief["context"] or "(none provided)"),
         P("Interpretation of Requirements", H2), P(und["objective"])]
    s += [P("Mapping of questions to data", H2), _table([["Question", "Analysis", "Columns", "Notes"]] + [[m["question"], m["analysis_type"], ", ".join(m["columns"]) or "—", m["rationale"]] for m in und["mappings"]], [5*cm, 2.3*cm, 3.5*cm, 6*cm])]
    _profile_section(d["profile"], s)
    s += [P("Proposed Cleaning Operations (NOT yet applied)", H2), P("No change is made to your data until you approve the operations below. The original file is never modified.")]
    s.append(_table([["ID", "Operation", "Column", "Reason", "Impact", "Risk"]] + [[c["id"], c["op"], c["column"] or "—", c["reason"], c["impact"], c["risk"]] for c in plan["cleaning_steps"]] if plan["cleaning_steps"] else [["No cleaning needed"]], [1*cm, 3*cm, 2.5*cm, 6.5*cm, 2.2*cm, 1.4*cm]))
    s += [P("Analysis Plan", H2)] + [P(f"• {x}") for x in plan["analysis_steps"]] + [P(f"Predictive analysis: {plan['predictive_reason']}")]
    _doc(path).build(s, onFirstPage=_footer(f"Preliminary report · {a['original_filename']}"), onLaterPages=_footer(f"Preliminary report · {a['original_filename']}"))

def final_report(path: Path, a: dict, chart_pngs: dict):
    d = a["data"]; brief = a["brief"]; narr = d["narrative"]; res = d["results"]; val = d["validation"]
    s = [P("Data Analysis Report", H1), P(f"Source file: {a['original_filename']}   |   Prepared {dt.date.today():%d %B %Y}   |   Checks: {val['summary']}", SM), Spacer(1, 8),
         P("Executive Summary", H2), P(narr["executive_summary"]), P("Business Problem", H2), P(brief["business_problem"])]
    s += [P("Answers to Your Questions", H2)]
    for i, (r, it) in enumerate(zip(res, narr["items"]), 1):
        blk = [P(f"Q{i}. {r['question']}", ParagraphStyle("q", parent=B, fontName="Helvetica-Bold", textColor=colors.HexColor("#1e3a8a"))),
               P(f"Answer: {it['answer']}"), P(f"Insight: {it['insight']}"), P(f"Recommendation: {it['recommendation']}")]
        if r["caveats"]: blk.append(P("Caveats: " + " ".join(r["caveats"]), SM))
        s.append(KeepTogether(blk))
        if r["table"]:
            keys = list(r["table"][0].keys())
            fmt = lambda v: f"{v:,.4g}" if isinstance(v, float) else v
            s += [Spacer(1, 4), _table([keys] + [[fmt(row[k]) for k in keys] for row in r["table"][:10]])]
        if r["chart"] and r["chart"]["id"] in chart_pngs: s += [Spacer(1, 4), Image(str(chart_pngs[r["chart"]["id"]]), width=15*cm, height=7.7*cm)]
        s.append(Spacer(1, 10))
    eda = d["eda"]
    s += [PageBreak(), P("Exploratory Analysis", H2)]
    if eda["top_correlations"]: s.append(_table([["Variable A", "Variable B", "Pearson r"]] + [[p["a"], p["b"], f"{p['r']:.3f}"] for p in eda["top_correlations"]]))
    for ch in eda["charts"][:3]:
        if ch["id"] in chart_pngs: s += [Spacer(1, 6), Image(str(chart_pngs[ch["id"]]), width=14*cm, height=7.2*cm)]
    s += [PageBreak(), P("Data Cleaning Log", H2), P(f"Original: {d['rows_original']:,} rows. Cleaned: {d['rows_cleaned']:,} rows. The original file was preserved unchanged.")]
    s.append(_table([["ID", "Operation", "Column", "Status", "Detail"]] + [[c["id"], c["op"], c["column"] or "—", c["status"], c["detail"]] for c in d["cleaning_log"]] if d["cleaning_log"] else [["No cleaning operations were proposed."]], [1*cm, 3.2*cm, 3*cm, 2*cm, 7.4*cm]))
    s += [P("Validation", H2), _table([["Check", "Result", "Detail"]] + [[c["check"], "PASS" if c["passed"] else "FAIL", c["detail"]] for c in val["checks"]], [8*cm, 1.6*cm, 7*cm])]
    s += [P("Methodology & Limitations", H2), P("All figures were calculated directly from the cleaned dataset using standard statistical routines. Significance tests use a 5% threshold. Correlation does not imply causation. Predictive models are compared by five-fold cross-validation and a held-out 20% test set, against a simple baseline.")]
    _doc(path).build(s, onFirstPage=_footer(f"Analysis report · {a['original_filename']}"), onLaterPages=_footer(f"Analysis report · {a['original_filename']}"))

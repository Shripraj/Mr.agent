import io, json, uuid, zipfile
import datetime as dt
from typing import get_args
from pathlib import Path
from flask import Flask, jsonify, request, send_file, abort
from flask_cors import CORS
from pydantic import ValidationError
import config, db
from schemas import Brief, CleaningStep, CleanOp
from services import workflow, insights, rag

DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

def create_app():
    app = Flask(__name__, static_folder=str(DIST), static_url_path="") if DIST.exists() else Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_UPLOAD_MB * 1024 * 1024
    CORS(app); db.init_db()

    @app.errorhandler(413)
    def too_big(_): return jsonify(error=f"File exceeds {config.MAX_UPLOAD_MB} MB limit."), 413

    @app.get("/api/health")
    def health(): return jsonify(ok=True, llm="groq" if config.GROQ_API_KEY else "rule-based fallback (no GROQ_API_KEY)")

    @app.post("/api/analyses")
    def create():
        f = request.files.get("file")
        if not f or not f.filename: return jsonify(error="A CSV or Excel file is required."), 400
        ext = Path(f.filename).suffix.lower()
        if ext not in config.ALLOWED_EXT: return jsonify(error=f"Unsupported file type '{ext}'. Use CSV or Excel."), 400
        qs = request.form.get("questions", "")
        try: questions = json.loads(qs) if qs.strip().startswith("[") else [q.strip() for q in qs.splitlines() if q.strip()]
        except json.JSONDecodeError: questions = [q.strip() for q in qs.splitlines() if q.strip()]
        try: brief = Brief(business_problem=request.form.get("business_problem", "").strip(), context=request.form.get("context", ""), questions=questions)
        except ValidationError as e: return jsonify(error="Provide a business problem and at least one question.", details=json.loads(e.json())), 400
        aid = uuid.uuid4().hex[:12]; d = config.STORAGE / aid; d.mkdir(parents=True)
        path = d / f"original{ext}"; f.save(path)           # server-generated filename: no path traversal
        db.new_analysis(aid, Path(f.filename).name, path, brief.model_dump())
        try: workflow.start(aid)
        except Exception as e: db.update(aid, status="failed", error=str(e))
        return jsonify(view(aid)), 201

    def view(aid):
        a = db.get(aid)
        if not a: abort(404)
        a.pop("original_path", None); a.pop("cleaned_path", None); return a

    @app.get("/api/analyses/<aid>")
    def get(aid): return jsonify(view(aid))

    @app.get("/api/analyses/<aid>/events")
    def events(aid):
        with db.connect() as c: rows = c.execute("SELECT ts,kind,message FROM events WHERE analysis_id=? ORDER BY id", (aid,)).fetchall()
        return jsonify([dict(r) for r in rows])

    @app.post("/api/analyses/<aid>/approve")
    def approve(aid):
        a = db.get(aid)
        if not a: abort(404)
        if a["status"] != "awaiting_approval": return jsonify(error=f"Analysis is in state '{a['status']}', not awaiting approval."), 409
        body = request.get_json(silent=True) or {}
        ids, custom, mlc = body.get("approved_ids"), body.get("custom_steps", []), body.get("ml") or {}
        plan = a["data"]["plan"]; valid = {s["id"] for s in plan["cleaning_steps"]}
        cols = {c["name"] for c in a["data"]["profile"]["column_profiles"]}
        if not isinstance(ids, list) or not set(ids) <= valid: return jsonify(error="approved_ids must be a list of plan step ids."), 400
        ops = set(get_args(CleanOp))
        for i, cs in enumerate(custom if isinstance(custom, list) else [], 1):
            op, col = cs.get("op"), cs.get("column")
            if op not in ops or (op != "drop_duplicates" and col not in cols): return jsonify(error=f"Invalid custom operation #{i}."), 400
            step = CleaningStep(id=f"c{i}", op=op, column=None if op == "drop_duplicates" else col, reason="Added by user", impact="", risk="medium").model_dump()
            plan["cleaning_steps"].append(step); ids.append(step["id"])
        allowed = {o["id"] for o in plan["ml"]["options"]}
        models = [m for m in mlc.get("models", []) if m in allowed]
        target = mlc.get("target")
        if mlc.get("enabled") and any(m != "kmeans" for m in models) and target not in cols: return jsonify(error="Choose a valid target column for the models."), 400
        db.update(aid, plan=plan, ml_config={"enabled": bool(mlc.get("enabled")) and bool(models), "target": target, "models": models})
        try: workflow.approve(aid, ids)
        except Exception as e: db.update(aid, status="failed", error=str(e))
        return jsonify(view(aid))

    def awaiting_insights(aid):
        a = db.get(aid)
        if not a: abort(404)
        return a

    @app.put("/api/analyses/<aid>/insights")
    def edit_insights(aid):
        a = awaiting_insights(aid)
        if a["status"] != "awaiting_insights": return jsonify(error="Insights can only be edited before they are approved."), 409
        try: warn = insights.apply_edit(aid, request.get_json(silent=True) or {})
        except (ValidationError, ValueError) as e: return jsonify(error=str(e)), 400
        return jsonify(view(aid) | {"warnings": warn})

    @app.post("/api/analyses/<aid>/insights/revise")
    def revise_insights(aid):
        a = awaiting_insights(aid)
        if a["status"] != "awaiting_insights": return jsonify(error="Insights can only be changed before they are approved."), 409
        instr = ((request.get_json(silent=True) or {}).get("instruction") or "").strip()
        if len(instr) < 3: return jsonify(error="Describe the change you want."), 400
        out = insights.revise(aid, instr)
        return jsonify(view(aid) | {"revision": out})

    @app.post("/api/analyses/<aid>/insights/approve")
    def approve_insights(aid):
        a = awaiting_insights(aid)
        if a["status"] != "awaiting_insights": return jsonify(error=f"Analysis is in state '{a['status']}'."), 409
        try: workflow.approve_insights(aid)
        except Exception as e: db.update(aid, status="failed", error=str(e))
        return jsonify(view(aid))

    @app.post("/api/analyses/<aid>/save")
    def save(aid):
        a = db.get(aid)
        if not a: abort(404)
        if a["status"] != "completed": return jsonify(error="Only completed reports can be saved."), 409
        name = ((request.get_json(silent=True) or {}).get("name") or "").strip()[:120]
        if not name: return jsonify(error="Enter a name for the report."), 400
        db.update(aid, saved_name=name, saved_at=dt.datetime.now(dt.timezone.utc).isoformat())
        return jsonify(view(aid))

    @app.get("/api/reports")
    def reports_list(): return jsonify([r for r in db.list_all() if r["status"] != "failed"])

    @app.post("/api/analyses/<aid>/chat")
    def chat(aid):
        a = db.get(aid)
        if not a: abort(404)
        if "results" not in a["data"]: return jsonify(error="Run the analysis before asking questions."), 409
        body = request.get_json(silent=True) or {}; q = (body.get("question") or "").strip()
        if len(q) < 2: return jsonify(error="Ask a question."), 400
        return jsonify(rag.answer(q, a, body.get("sources") or None))

    @app.get("/api/analyses/<aid>/download/<kind>")
    def download(aid, kind):
        a = db.get(aid)
        if not a: abort(404)
        d = config.STORAGE / aid
        files = {"preliminary_pdf": (d / "preliminary_report.pdf", "preliminary_report.pdf"), "final_pdf": (d / "final_report.pdf", "final_report.pdf"),
                 "cleaned_csv": (d / "cleaned.csv", "cleaned_data.csv"), "cleaned_xlsx": (d / "cleaned.xlsx", "cleaned_data.xlsx")}
        if kind == "package":
            if not (d / "final_report.pdf").exists(): abort(404)
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                for src, arc in [(d / "final_report.pdf", "final_report.pdf"), (d / "cleaned.csv", "cleaned_data.csv"), (d / "cleaned.xlsx", "cleaned_data.xlsx")]:
                    if src.exists(): z.write(src, arc)
                for p in sorted((d / "charts").glob("*.png")): z.write(p, f"charts/{p.name}")
            buf.seek(0); return send_file(buf, mimetype="application/zip", as_attachment=True, download_name="analysis_package.zip")
        if kind == "charts_zip":
            pngs = sorted((d / "charts").glob("*.png"))
            if not pngs: abort(404)
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z: [z.write(p, p.name) for p in pngs]
            buf.seek(0); return send_file(buf, mimetype="application/zip", as_attachment=True, download_name="charts.zip")
        if kind not in files or not files[kind][0].exists(): abort(404)
        return send_file(files[kind][0], as_attachment=request.args.get('inline') != '1', download_name=files[kind][1])

    if DIST.exists():   # single-process mode: serve the built React app from Flask
        @app.get("/")
        def index(): return app.send_static_file("index.html")

    return app

if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)

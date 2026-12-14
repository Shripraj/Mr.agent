<<<<<<< HEAD
# Semi-Autonomous AI Data Analyst Agent

Upload a CSV/Excel file, describe a business problem and questions, review an automatic data profile and cleaning plan,
**approve** the cleaning steps, and receive computed answers, charts, recommendations and a professional PDF report.

**Stack:** React + Vite + Tailwind · Flask · LangGraph (SQLite checkpoints) · Pydantic · Pandas/NumPy/SciPy · Plotly + Matplotlib · ReportLab · SQLite · Groq API.

## Quick start (one command)
```bash
./run.sh        # Windows: run.bat   ->  open http://localhost:5000
```
The built frontend is included in `frontend/dist` and served by Flask. Try it with `sample_data/sales_sample.csv` and the questions in `sample_data/questions.txt`. Add `GROQ_API_KEY` to `backend/.env` to enable the LLM (optional).

## Development mode (hot reload)

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # add GROQ_API_KEY (optional, see below)
python app.py                 # http://localhost:5000

# frontend (second terminal)
cd frontend
npm install
npm run dev                   # http://localhost:5173  (proxies /api to :5000)

# tests (full upload -> approve -> PDF flow)
cd backend && python -m pytest tests -q
```

## Workflow (LangGraph, two approval gates)

`profile → understand → plan → prelim_report → ⏸ approve plan → clean → analyze (+validate) → narrate → ⏸ approve insights → final_report`

UI (slides left at each step): **1 Data** (upload + problem) → **2 Plan** (KPIs, cleaning checklist you can untick/remove/add to, ML model selection) → **3 Insights** (editable text, "request changes", version history) → **4 Report** (PDF preview, **Save to computer** via the system Save As dialog in Chrome/Edge or a normal download elsewhere — as a PDF or a full ZIP package of PDF + cleaned CSV/Excel + charts). An **Assistant** drawer answers questions about the analysis (RAG), and **History** reopens earlier analyses.

* `interrupt_before=["clean", "final_report"]`: nothing is cleaned until the plan is approved, and no report is produced until the insights are approved. State is checkpointed in SQLite.
* The original upload is never rewritten (SHA-256 re-checked in validation). Cleaning runs on a copy and every step is logged (applied / rejected / skipped).

## Accuracy measures
* **Models:** linear/logistic regression, random forest, gradient boosting (scikit-learn), compared by 5-fold cross-validation + a held-out 20% test set, against a baseline (mean / majority class). Fixed seeds; permutation importance for drivers; leakage, weak-model and overfitting warnings. K-means segmentation with silhouette-chosen k. Without scikit-learn the app falls back to a NumPy linear model and marks the other models unavailable.
* **Statistics:** 95% confidence intervals (means, correlations), Welch t-test / ANOVA with η² effect size, Kruskal-Wallis, trend regression, robust caveats when outliers or skew distort means.
* **Validation:** headline numbers recomputed through independent code; models retrained to confirm identical scores; original-file hash; finite-value and row-count checks.
* **LLM guardrails:** structured JSON validated by Pydantic; invented columns repaired; every number in generated or revised text must exist in the computed results. Manual edits containing numbers not found in the results are flagged.
* **Assistant (RAG):** BM25 retrieval over profile, cleaning log, results and insights; answers only from retrieved text, cites sources, and says when it cannot find an answer. Without a Groq key it returns the best matching passage.

## Tests
`cd backend && python -m pytest tests -q` (API, ML accuracy on known signals, guardrails)
`cd frontend && npm test` (full UI journey against a running backend on :5000)

## API
`POST /api/analyses` · `GET /api/analyses/<id>` · `POST …/approve {approved_ids, custom_steps, ml}` · `PUT …/insights` · `POST …/insights/revise {instruction}` · `POST …/insights/approve` · `POST …/save {name}` · `GET /api/reports` · `POST …/chat {question, sources}` · `GET /api/analyses/<id>/download/{preliminary_pdf|final_pdf|cleaned_csv|cleaned_xlsx|charts_zip}`

## Layout
```
backend/  app.py config.py db.py schemas.py conftest.py
          services/ profiling llm planner cleaning analysis validation charts reports workflow
          tests/
frontend/ src/App.jsx src/api.js src/components/{UploadForm,ProfileView,ApprovalPanel,Results,Chart}.jsx
```

## Notes / limitations
* Processing runs synchronously inside the request (fine for datasets up to the 25 MB default limit); move `workflow.start/approve` to a task queue for larger data.
* PostgreSQL: all SQL lives in `db.py` with parameterised queries; set `DATABASE_URL` and swap `connect()` (and `?` placeholders) for psycopg. LangGraph's `SqliteSaver` can be swapped for `PostgresSaver`.
* Predictive analysis is a linear baseline (NumPy least squares), run only when a question asks for drivers/prediction and ≥50 complete rows exist.
* Authentication / multi-user isolation is not included; add it before exposing the service publicly.
=======
# Mr.agent
>>>>>>> 98afaac520fbdd66bb0fad1b175344718322a3cc

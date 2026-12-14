import json
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import plotly.graph_objects as go

PAL = "#2563eb"

def to_plotly(spec: dict) -> dict:
    k = spec["kind"]
    if k == "bar": tr = go.Bar(x=spec["x"], y=spec["y"], marker_color=PAL)
    elif k == "hbar": tr = go.Bar(x=spec["y"], y=spec["x"], orientation="h", marker_color=PAL)
    elif k == "line": tr = go.Scatter(x=spec["x"], y=spec["y"], mode="lines+markers", line=dict(color=PAL))
    else: tr = go.Scatter(x=spec["x"], y=spec["y"], mode="markers", marker=dict(color=PAL, opacity=.6))
    fig = go.Figure(tr)
    fig.update_layout(title=spec["title"], xaxis_title=spec["xlabel"], yaxis_title=spec["ylabel"], template="plotly_white",
                      margin=dict(l=60, r=20, t=50, b=60), height=380)
    if k == "hbar": fig.update_yaxes(autorange="reversed")
    return json.loads(fig.to_json())

def to_png(spec: dict, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(7, 3.6), dpi=140); k = spec["kind"]
    if k == "bar": ax.bar(range(len(spec["x"])), spec["y"], color=PAL); ax.set_xticks(range(len(spec["x"]))); ax.set_xticklabels([(f"{v:,.0f}" if abs(v) >= 100 else f"{v:.3g}") if isinstance(v, float) else str(v) for v in spec["x"]], rotation=45 if len(spec["x"]) > 6 else 0, ha="right" if len(spec["x"]) > 6 else "center", fontsize=7)
    elif k == "hbar": ax.barh(range(len(spec["x"])), spec["y"], color=PAL); ax.set_yticks(range(len(spec["x"]))); ax.set_yticklabels(spec["x"], fontsize=7); ax.invert_yaxis()
    elif k == "line":
        ax.plot(spec["x"], spec["y"], marker="o", ms=3, color=PAL); step = max(1, len(spec["x"]) // 8)
        ax.set_xticks(range(0, len(spec["x"]), step)); ax.set_xticklabels(spec["x"][::step], rotation=45, ha="right", fontsize=7)
    else: ax.scatter(spec["x"], spec["y"], s=8, alpha=.5, color=PAL)
    ax.set_title(spec["title"], fontsize=10); ax.set_xlabel(spec["xlabel"], fontsize=8); ax.set_ylabel(spec["ylabel"], fontsize=8)
    ax.spines[["top", "right"]].set_visible(False); fig.tight_layout(); fig.savefig(path); plt.close(fig)
    return path

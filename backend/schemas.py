from typing import Literal, Optional
from pydantic import BaseModel, Field

class Brief(BaseModel):
    business_problem: str = Field(min_length=3)
    context: str = ""
    questions: list[str] = Field(min_length=1)

# ---- Understanding / planning -------------------------------------------------
class QuestionMapping(BaseModel):
    question: str
    columns: list[str] = []
    analysis_type: Literal["aggregate", "group_compare", "correlation", "trend",
                           "distribution", "top_n", "prediction", "missing_info"]
    target: Optional[str] = None          # numeric measure
    group_by: Optional[str] = None        # categorical dimension
    time_column: Optional[str] = None
    agg: Literal["mean", "sum", "count", "median", "min", "max"] = "mean"
    top_n: int = 5
    features: list[str] = []              # prediction features
    rationale: str = ""

class Understanding(BaseModel):
    objective: str
    key_metrics: list[str] = []
    assumptions: list[str] = []
    mappings: list[QuestionMapping]

CleanOp = Literal["drop_duplicates", "fill_numeric_median", "fill_categorical_mode",
                  "drop_rows_missing", "drop_column", "cap_outliers_iqr", "strip_whitespace",
                  "parse_dates", "convert_numeric"]

class CleaningStep(BaseModel):
    id: str
    op: CleanOp
    column: Optional[str] = None
    reason: str
    impact: str = ""
    risk: Literal["low", "medium", "high"] = "low"

class MLConfig(BaseModel):
    enabled: bool = False
    target: Optional[str] = None
    models: list[str] = []
    targets: list[str] = []
    options: list[dict] = []
    reason: str = ""

class Plan(BaseModel):
    ml: MLConfig = MLConfig()
    cleaning_steps: list[CleaningStep]
    analysis_steps: list[str]
    predictive_recommended: bool = False
    predictive_reason: str = ""

class InsightText(BaseModel):
    question: str
    answer: str
    insight: str
    recommendation: str

class Narrative(BaseModel):
    executive_summary: str
    items: list[InsightText]

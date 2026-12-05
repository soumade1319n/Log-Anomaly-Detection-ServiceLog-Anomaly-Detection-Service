"""Pydantic schemas for API requests and responses."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


class HealthResponse(BaseModel):
    status: str = "ok"
    model_version: str
    selected_model: str
    templates_loaded: int


class BlockPrediction(BaseModel):
    block_id: str
    is_anomaly: bool
    label: str
    anomaly_score: float = Field(ge=0.0, le=1.0)
    line_count: int = Field(ge=0)
    event_counts: dict[str, int]


class TemplateSummary(BaseModel):
    event_id: str
    template: str
    count: int = Field(ge=0)


class PredictionSummary(BaseModel):
    total_lines: int = Field(ge=0)
    parsed_lines: int = Field(ge=0)
    unmatched_lines: int = Field(ge=0)
    lines_without_block_id: int = Field(ge=0)
    total_blocks: int = Field(ge=0)
    normal_blocks: int = Field(ge=0)
    anomalous_blocks: int = Field(ge=0)
    anomaly_rate: float = Field(ge=0.0, le=1.0)
    processing_time_ms: float = Field(ge=0.0)


class PredictResponse(BaseModel):
    model_version: str
    summary: PredictionSummary
    blocks: list[BlockPrediction]
    top_templates: list[TemplateSummary]


class PredictLinesRequest(BaseModel):
    lines: list[str] = Field(min_length=1, description="List of raw HDFS log lines")

    @field_validator("lines")
    @classmethod
    def validate_non_empty_lines(cls, v: list[str]) -> list[str]:
        if not any(line.strip() for line in v):
            raise ValueError("At least one non-empty log line is required.")
        return v


class MetricsResponse(BaseModel):
    model_version: str
    selected_model: str
    dataset: str
    trained_at: str
    random_seed: int
    split: dict[str, Any]
    precision: float
    recall: float
    f1: float
    accuracy: float
    roc_auc: float | None = None
    confusion_matrix: dict[str, Any]
    model_comparison: dict[str, Any]


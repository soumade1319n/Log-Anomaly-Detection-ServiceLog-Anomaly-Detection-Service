"""Model loading and anomaly scoring service."""

from __future__ import annotations

import json
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from backend.app.features import build_feature_vectors
from backend.app.parser import HDFSLogParser
from backend.app.schemas import (
    BlockPrediction,
    HealthResponse,
    PredictionSummary,
    PredictResponse,
    TemplateSummary,
)


class AnomalyService:
    """Encapsulates trained Drain3 parser, feature columns, and ML model."""

    def __init__(self, artifacts_dir: Path) -> None:
        self.artifacts_dir = artifacts_dir
        self.parser = HDFSLogParser(artifacts_dir)

        model_path = artifacts_dir / "model.joblib"
        columns_path = artifacts_dir / "feature_columns.json"
        metrics_path = artifacts_dir / "metrics.json"

        if not model_path.exists():
            raise FileNotFoundError(f"Missing model artifact: {model_path}")
        if not columns_path.exists():
            raise FileNotFoundError(f"Missing feature columns artifact: {columns_path}")
        if not metrics_path.exists():
            raise FileNotFoundError(f"Missing metrics artifact: {metrics_path}")

        self.model = joblib.load(model_path)
        with open(columns_path, encoding="utf-8") as f:
            self.feature_columns: list[str] = json.load(f)
        with open(metrics_path, encoding="utf-8") as f:
            self.metrics: dict[str, Any] = json.load(f)

        self.model_version: str = str(self.metrics.get("model_version", "1.0.0"))
        self.selected_model: str = str(self.metrics.get("selected_model", "random_forest"))

    def get_health(self) -> HealthResponse:
        return HealthResponse(
            status="ok",
            model_version=self.model_version,
            selected_model=self.selected_model,
            templates_loaded=self.parser.num_templates,
        )

    def get_metrics(self) -> dict[str, Any]:
        return self.metrics

    def _score_matrix(self, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Return (binary_predictions, anomaly_scores_in_0_1)."""
        if self.selected_model == "isolation_forest":
            raw_pred = self.model.predict(X)
            preds = (raw_pred == -1).astype(int)
            scores = 1.0 / (1.0 + np.exp(self.model.decision_function(X)))
            return preds, scores

        preds = self.model.predict(X).astype(int)
        if hasattr(self.model, "predict_proba"):
            scores = self.model.predict_proba(X)[:, 1]
        else:
            scores = preds.astype(float)
        return preds, scores

    def predict_lines(self, lines: Iterable[str]) -> PredictResponse:
        start = time.perf_counter()
        parsed = self.parser.parse_lines(lines)

        block_ids = sorted(parsed.block_line_counts.keys())
        X = build_feature_vectors(
            block_ids=block_ids,
            block_event_counts=parsed.block_event_counts,
            feature_columns=self.feature_columns,
        )

        blocks: list[BlockPrediction] = []
        anomalous_blocks = 0

        if len(block_ids) > 0:
            preds, scores = self._score_matrix(X)
            for idx, blk in enumerate(block_ids):
                is_anom = bool(preds[idx] == 1)
                if is_anom:
                    anomalous_blocks += 1
                event_counts = dict(sorted(parsed.block_event_counts.get(blk, {}).items()))
                blocks.append(
                    BlockPrediction(
                        block_id=blk,
                        is_anomaly=is_anom,
                        label="anomaly" if is_anom else "normal",
                        anomaly_score=round(float(scores[idx]), 4),
                        line_count=int(parsed.block_line_counts[blk]),
                        event_counts=event_counts,
                    )
                )

            # Sort anomalous/highest-risk blocks to the top
            blocks.sort(key=lambda b: (not b.is_anomaly, -b.anomaly_score, b.block_id))

        total_blocks = len(block_ids)
        normal_blocks = total_blocks - anomalous_blocks
        anomaly_rate = round(anomalous_blocks / total_blocks, 4) if total_blocks > 0 else 0.0

        top_templates = [
            TemplateSummary(
                event_id=event_id,
                template=self.parser.template_map.get(event_id, "<unknown>"),
                count=int(count),
            )
            for event_id, count in parsed.template_counts.most_common(15)
        ]

        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        summary = PredictionSummary(
            total_lines=parsed.total_lines,
            parsed_lines=parsed.parsed_lines,
            unmatched_lines=parsed.unmatched_lines,
            lines_without_block_id=parsed.lines_without_block_id,
            total_blocks=total_blocks,
            normal_blocks=normal_blocks,
            anomalous_blocks=anomalous_blocks,
            anomaly_rate=anomaly_rate,
            processing_time_ms=elapsed_ms,
        )

        return PredictResponse(
            model_version=self.model_version,
            summary=summary,
            blocks=blocks,
            top_templates=top_templates,
        )


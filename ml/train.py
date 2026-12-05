"""Train Drain3 template miner and anomaly detection models on Loghub HDFS data."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from drain3 import TemplateMiner
from drain3.file_persistence import FilePersistence
from drain3.masking import MaskingInstruction
from drain3.template_miner_config import TemplateMinerConfig
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.hdfs_data import (
    extract_block_id,
    extract_log_content,
    generate_hdfs_dataset,
    load_real_hdfs_blocks,
)

MODEL_VERSION = "1.0.0"

DEFAULT_MASKING_RULES = [
    {"regex_pattern": r"blk_-?\d+", "mask_with": "BLK"},
    {"regex_pattern": r"(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?", "mask_with": "IP"},
    {"regex_pattern": r"/[\w./$-]+", "mask_with": "PATH"},
    {"regex_pattern": r"\b\d+\b", "mask_with": "NUM"},
]


def build_drain3_config(
    depth: int = 4,
    sim_th: float = 0.85,
    max_children: int = 100,
) -> TemplateMinerConfig:
    """Create a deterministic Drain3 config for HDFS log parsing."""
    config = TemplateMinerConfig()
    config.drain_depth = depth
    config.drain_sim_th = sim_th
    config.drain_max_children = max_children
    config.drain_extra_delimiters = ["_", ":", "=", ","]
    config.masking_instructions = [
        MaskingInstruction(rule["regex_pattern"], rule["mask_with"])
        for rule in DEFAULT_MASKING_RULES
    ]
    return config


def build_feature_matrix_from_counts(
    block_ids: list[str],
    block_event_counts: dict[str, Counter[str]],
    feature_columns: list[str],
) -> np.ndarray:
    """Build an aligned float32 feature matrix from pre-counted block event frequencies."""
    col_index = {col: idx for idx, col in enumerate(feature_columns)}
    matrix = np.zeros((len(block_ids), len(feature_columns)), dtype=np.float32)

    for row_idx, blk in enumerate(block_ids):
        for col_name, cnt in block_event_counts.get(blk, {}).items():
            col_idx = col_index.get(col_name)
            if col_idx is not None:
                matrix[row_idx, col_idx] = cnt

    return matrix


def build_feature_matrix(
    block_ids: list[str],
    block_lines: dict[str, list[str]],
    miner: TemplateMiner,
    feature_columns: list[str],
) -> np.ndarray:
    """Parse lines per block with frozen Drain3 templates and build event-count vectors."""
    col_index = {col: idx for idx, col in enumerate(feature_columns)}
    matrix = np.zeros((len(block_ids), len(feature_columns)), dtype=np.float32)

    for row_idx, blk in enumerate(block_ids):
        counts: Counter[str] = Counter()
        for line in block_lines.get(blk, []):
            content = extract_log_content(line)
            cluster = miner.match(content)
            if cluster is not None:
                col_name = f"E{cluster.cluster_id}"
                if col_name in col_index:
                    counts[col_name] += 1
        for col_name, cnt in counts.items():
            matrix[row_idx, col_index[col_name]] = cnt

    return matrix


def evaluate_binary_predictions(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_scores: np.ndarray | None = None,
) -> dict[str, Any]:
    """Compute precision, recall, F1, accuracy, ROC-AUC, and confusion matrix."""
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(x) for x in cm.ravel())

    result: dict[str, Any] = {
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "confusion_matrix": {
            "matrix": [[tn, fp], [fn, tp]],
            "tn": tn,
            "fp": fp,
            "fn": fn,
            "tp": tp,
        },
    }
    if y_scores is not None and len(np.unique(y_true)) > 1:
        result["roc_auc"] = round(float(roc_auc_score(y_true, y_scores)), 4)
    else:
        result["roc_auc"] = None
    return result


def train_and_export(
    artifacts_dir: Path,
    data_dir: Path | None = None,
    num_blocks: int = 5000,
    max_blocks: int | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Run end-to-end training, model comparison, and artifact export."""
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    if data_dir is not None:
        block_lines, labels = load_real_hdfs_blocks(
            data_dir, max_blocks=max_blocks, seed=seed
        )
        dataset_source = (
            f"Loghub HDFS_v1 ({len(block_lines):,} blocks)"
            if max_blocks is not None
            else f"Loghub HDFS_v1 full ({len(block_lines):,} blocks)"
        )
    else:
        lines, labels = generate_hdfs_dataset(
            num_blocks=num_blocks, anomaly_ratio=0.04, seed=seed
        )
        block_lines = defaultdict(list)
        for line in lines:
            blk = extract_block_id(line)
            if blk and blk in labels:
                block_lines[blk].append(line)
        block_lines = dict(block_lines)
        dataset_source = f"Loghub-compatible HDFS benchmark ({num_blocks} blocks)"

    valid_blocks = sorted(block_lines.keys())
    y_all = np.array([labels[blk] for blk in valid_blocks], dtype=np.int64)

    train_blocks, test_blocks, y_train, y_test = train_test_split(
        valid_blocks,
        y_all,
        test_size=0.2,
        stratify=y_all,
        random_state=seed,
    )

    state_path = artifacts_dir / "drain3_state.bin"
    if state_path.exists():
        state_path.unlink()

    config = build_drain3_config()
    persistence = FilePersistence(str(state_path))
    miner = TemplateMiner(persistence_handler=persistence, config=config)

    # Learn templates strictly from training split and record counts in a single pass
    train_counts: dict[str, Counter[str]] = {}
    for blk in train_blocks:
        counts: Counter[str] = Counter()
        for line in block_lines[blk]:
            content = extract_log_content(line)
            res = miner.add_log_message(content)
            counts[f"E{res['cluster_id']}"] += 1
        train_counts[blk] = counts

    miner.save_state("training_complete")

    clusters = sorted(miner.drain.clusters, key=lambda c: c.cluster_id)
    feature_columns = [f"E{c.cluster_id}" for c in clusters]

    X_train = build_feature_matrix_from_counts(train_blocks, train_counts, feature_columns)
    X_test = build_feature_matrix(test_blocks, block_lines, miner, feature_columns)

    # Compare 3 models required by PRD Section 7
    models: dict[str, Any] = {
        "logistic_regression": Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    LogisticRegression(
                        class_weight="balanced",
                        max_iter=1000,
                        random_state=seed,
                    ),
                ),
            ]
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=200,
            max_depth=16,
            class_weight="balanced",
            random_state=seed,
            n_jobs=-1,
        ),
        "isolation_forest": IsolationForest(
            n_estimators=200,
            contamination=float(np.clip(y_train.mean(), 0.005, 0.25)),
            random_state=seed,
            n_jobs=-1,
        ),
    }

    comparison: dict[str, dict[str, Any]] = {}
    trained_models: dict[str, Any] = {}

    for name, model in models.items():
        if name == "isolation_forest":
            model.fit(X_train)
            raw_pred = model.predict(X_test)
            y_pred = (raw_pred == -1).astype(int)
            # Lower decision_function means more anomalous
            scores = 1.0 / (1.0 + np.exp(model.decision_function(X_test)))
        else:
            model.fit(X_train, y_train)
            y_pred = model.predict(X_test)
            scores = model.predict_proba(X_test)[:, 1]

        trained_models[name] = model
        comparison[name] = evaluate_binary_predictions(y_test, y_pred, scores)

    # Select best model by Anomaly F1; prefer Random Forest on ties
    preference_order = {"random_forest": 2, "logistic_regression": 1, "isolation_forest": 0}
    best_name = max(
        comparison.keys(),
        key=lambda m: (comparison[m]["f1"], comparison[m]["recall"], preference_order[m]),
    )
    best_model = trained_models[best_name]

    # Export artifacts
    model_path = artifacts_dir / "model.joblib"
    joblib.dump(best_model, model_path)

    templates_payload = [
        {
            "event_id": f"E{c.cluster_id}",
            "cluster_id": int(c.cluster_id),
            "template": c.get_template(),
            "train_count": int(c.size),
        }
        for c in clusters
    ]
    with open(artifacts_dir / "templates.json", "w", encoding="utf-8") as f:
        json.dump(templates_payload, f, indent=2)

    with open(artifacts_dir / "feature_columns.json", "w", encoding="utf-8") as f:
        json.dump(feature_columns, f, indent=2)

    with open(artifacts_dir / "drain3_config.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "depth": config.drain_depth,
                "sim_th": config.drain_sim_th,
                "max_children": config.drain_max_children,
                "extra_delimiters": config.drain_extra_delimiters,
                "masking_rules": DEFAULT_MASKING_RULES,
            },
            f,
            indent=2,
        )

    best_metrics = comparison[best_name]
    metrics_payload = {
        "model_version": MODEL_VERSION,
        "selected_model": best_name,
        "dataset": dataset_source,
        "trained_at": datetime.now(UTC).isoformat(),
        "random_seed": seed,
        "split": {
            "train_blocks": len(train_blocks),
            "test_blocks": len(test_blocks),
            "train_anomalies": int(y_train.sum()),
            "test_anomalies": int(y_test.sum()),
            "num_templates": len(feature_columns),
        },
        "precision": best_metrics["precision"],
        "recall": best_metrics["recall"],
        "f1": best_metrics["f1"],
        "accuracy": best_metrics["accuracy"],
        "roc_auc": best_metrics["roc_auc"],
        "confusion_matrix": best_metrics["confusion_matrix"],
        "model_comparison": comparison,
    }
    with open(artifacts_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(metrics_payload, f, indent=2)

    return metrics_payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Train HDFS Log Anomaly Detection model")
    parser.add_argument(
        "--artifacts-dir",
        type=Path,
        default=Path("artifacts"),
        help="Directory to write model.joblib, templates, feature_columns, and metrics.json",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Optional directory with real Loghub HDFS.log and anomaly_label.csv",
    )
    parser.add_argument(
        "--num-blocks",
        type=int,
        default=5000,
        help="Number of HDFS block sessions to generate when --data-dir is omitted",
    )
    parser.add_argument(
        "--max-blocks",
        type=int,
        default=None,
        help="Optional max blocks (stratified) to sample from real HDFS.log",
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    args = parser.parse_args()

    metrics = train_and_export(
        artifacts_dir=args.artifacts_dir,
        data_dir=args.data_dir,
        num_blocks=args.num_blocks,
        max_blocks=args.max_blocks,
        seed=args.seed,
    )
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()


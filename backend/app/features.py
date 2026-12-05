"""Feature matrix builder aligning block event counts to training columns."""

from __future__ import annotations

from collections import Counter

import numpy as np


def build_feature_vectors(
    block_ids: list[str],
    block_event_counts: dict[str, Counter[str]],
    feature_columns: list[str],
) -> np.ndarray:
    """Build an (n_blocks, n_features) float32 matrix in saved column order."""
    if not block_ids:
        return np.empty((0, len(feature_columns)), dtype=np.float32)

    col_index = {col: idx for idx, col in enumerate(feature_columns)}
    matrix = np.zeros((len(block_ids), len(feature_columns)), dtype=np.float32)

    for row_idx, blk in enumerate(block_ids):
        counts = block_event_counts.get(blk)
        if not counts:
            continue
        for event_id, count in counts.items():
            col_idx = col_index.get(event_id)
            if col_idx is not None:
                matrix[row_idx, col_idx] = float(count)

    return matrix


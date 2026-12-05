"""Unit tests for block-level feature vector builder."""

from __future__ import annotations

from collections import Counter

import numpy as np

from backend.app.features import build_feature_vectors


def test_build_feature_vectors_order_and_missing_keys():
    feature_columns = ["E1", "E2", "E3"]
    block_ids = ["blk_1", "blk_2"]
    block_event_counts = {
        "blk_1": Counter({"E3": 4, "E1": 2, "E999": 10}),
        "blk_2": Counter({"E2": 1}),
    }

    matrix = build_feature_vectors(block_ids, block_event_counts, feature_columns)
    assert matrix.shape == (2, 3)
    assert matrix.dtype == np.float32
    np.testing.assert_array_equal(matrix[0], np.array([2.0, 0.0, 4.0], dtype=np.float32))
    np.testing.assert_array_equal(matrix[1], np.array([0.0, 1.0, 0.0], dtype=np.float32))


def test_build_feature_vectors_empty_blocks():
    matrix = build_feature_vectors([], {}, ["E1", "E2"])
    assert matrix.shape == (0, 2)


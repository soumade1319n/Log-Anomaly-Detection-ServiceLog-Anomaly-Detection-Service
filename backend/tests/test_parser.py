"""Unit tests for Drain3 log parser and block ID extraction."""

from __future__ import annotations

from pathlib import Path

from backend.app.parser import HDFSLogParser, extract_block_id, extract_log_content

ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "artifacts"


def test_extract_block_id():
    line = "081109 203615 148 INFO dfs.DataNode$DataXceiver: Receiving block blk_-1608999687919862906 src: /10.250.19.102:54106 dest: /10.250.19.102:50010"
    assert extract_block_id(line) == "blk_-1608999687919862906"
    assert extract_block_id("INFO dfs.DataNode: no block id here") is None


def test_extract_log_content_strips_hdfs_header():
    full = "081109 203615 148 INFO dfs.FSNamesystem: BLOCK* NameSystem.allocateBlock: /user/root/file blk_12345"
    assert (
        extract_log_content(full)
        == "BLOCK* NameSystem.allocateBlock: /user/root/file blk_12345"
    )
    raw = "Receiving block blk_12345 src: /10.0.0.1:50010 dest: /10.0.0.2:50010"
    assert extract_log_content(raw) == raw


def test_parser_reuses_trained_templates_read_only():
    parser = HDFSLogParser(ARTIFACTS_DIR)
    initial_template_count = parser.num_templates
    assert initial_template_count > 0

    lines = [
        "081109 203615 148 INFO dfs.FSNamesystem: BLOCK* NameSystem.allocateBlock: /user/test/a blk_111",
        "081109 203616 149 INFO dfs.DataNode$DataXceiver: Receiving block blk_111 src: /10.250.1.1:45000 dest: /10.250.1.2:50010",
        "081109 203617 150 INFO dfs.DataNode$DataXceiver: Completely unseen synthetic message xyzzy blk_111",
        "081109 203618 151 INFO dfs.DataNode: Heartbeat without block id",
        "",
    ]

    result = parser.parse_lines(lines)
    assert result.total_lines == 4
    assert result.parsed_lines >= 2
    assert result.unmatched_lines == 1
    assert result.lines_without_block_id == 1
    assert result.block_line_counts["blk_111"] == 3
    # Ensure no new templates were learned during inference
    assert len(parser.miner.drain.clusters) == initial_template_count


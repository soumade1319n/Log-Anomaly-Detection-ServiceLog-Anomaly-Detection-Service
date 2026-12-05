"""Integration tests for FastAPI endpoints and latency SLO."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.config import settings
from backend.app.main import create_app

ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "artifacts"

NORMAL_BLOCK_LINES = [
    "081109 203615 148 INFO dfs.FSNamesystem: BLOCK* NameSystem.allocateBlock: /user/root/part-00001 blk_1000000000000000001",
    "081109 203616 149 INFO dfs.DataNode$DataXceiver: Receiving block blk_1000000000000000001 src: /10.250.1.10:50010 dest: /10.250.1.11:50010",
    "081109 203617 150 INFO dfs.DataNode$DataXceiver: Receiving block blk_1000000000000000001 src: /10.250.1.10:50010 dest: /10.250.1.12:50010",
    "081109 203618 151 INFO dfs.DataNode$DataXceiver: Receiving block blk_1000000000000000001 src: /10.250.1.10:50010 dest: /10.250.1.13:50010",
    "081109 203619 152 INFO dfs.DataNode$PacketResponder: PacketResponder 0 for block blk_1000000000000000001 terminating",
    "081109 203620 153 INFO dfs.DataNode$PacketResponder: PacketResponder 1 for block blk_1000000000000000001 terminating",
    "081109 203621 154 INFO dfs.DataNode$PacketResponder: PacketResponder 2 for block blk_1000000000000000001 terminating",
    "081109 203622 155 INFO dfs.DataNode$DataXceiver: Received block blk_1000000000000000001 of size 67108864 from /10.250.1.10",
    "081109 203623 156 INFO dfs.DataNode$DataXceiver: Received block blk_1000000000000000001 of size 67108864 from /10.250.1.10",
    "081109 203624 157 INFO dfs.DataNode$DataXceiver: Received block blk_1000000000000000001 of size 67108864 from /10.250.1.10",
    "081109 203625 158 INFO dfs.FSNamesystem: BLOCK* NameSystem.addStoredBlock: blockMap updated: 10.250.1.11:50010 is added to blk_1000000000000000001 size 67108864",
    "081109 203626 159 INFO dfs.FSNamesystem: BLOCK* NameSystem.addStoredBlock: blockMap updated: 10.250.1.12:50010 is added to blk_1000000000000000001 size 67108864",
    "081109 203627 160 INFO dfs.FSNamesystem: BLOCK* NameSystem.addStoredBlock: blockMap updated: 10.250.1.13:50010 is added to blk_1000000000000000001 size 67108864",
]

ANOMALY_BLOCK_LINES = [
    "081109 204001 200 INFO dfs.FSNamesystem: BLOCK* NameSystem.allocateBlock: /user/root/part-00002 blk_-2000000000000000002",
    "081109 204002 201 INFO dfs.DataNode$DataXceiver: Receiving block blk_-2000000000000000002 src: /10.250.2.10:50010 dest: /10.250.2.11:50010",
    "081109 204003 202 INFO dfs.DataNode$DataXceiver: writeBlock blk_-2000000000000000002 received exception java.io.IOException: Connection reset by peer",
    "081109 204004 203 INFO dfs.DataNode$PacketResponder: PacketResponder 1 for block blk_-2000000000000000002 Interrupted",
    "081109 204005 204 WARN dfs.DataNode$DataXceiver: 10.250.2.11:50010:Exception writing block blk_-2000000000000000002 to mirror 10.250.2.12:50010",
    "081109 204006 205 INFO dfs.DataNode$DataXceiver: Exception in receiveBlock for block blk_-2000000000000000002 java.io.EOFException",
]


def test_health_and_metrics_endpoints():
    with TestClient(create_app(ARTIFACTS_DIR)) as client:
        health_resp = client.get("/health")
        assert health_resp.status_code == 200
        health_data = health_resp.json()
        assert health_data["status"] == "ok"
        assert health_data["model_version"]
        assert health_data["templates_loaded"] > 0
        assert "X-Process-Time-Ms" in health_resp.headers

        metrics_resp = client.get("/metrics")
        assert metrics_resp.status_code == 200
        metrics_data = metrics_resp.json()
        assert metrics_data["f1"] >= 0.90
        assert metrics_data["recall"] >= 0.90
        assert "confusion_matrix" in metrics_data
        assert "model_comparison" in metrics_data


def test_predict_file_and_lines():
    sample_lines = NORMAL_BLOCK_LINES + ANOMALY_BLOCK_LINES
    payload_bytes = ("\n".join(sample_lines)).encode("utf-8")

    with TestClient(create_app(ARTIFACTS_DIR)) as client:
        resp = client.post(
            "/predict",
            files={"file": ("sample.log", payload_bytes, "text/plain")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["summary"]["total_blocks"] == 2
        assert data["summary"]["anomalous_blocks"] == 1
        assert data["summary"]["normal_blocks"] == 1
        assert len(data["top_templates"]) > 0

        by_id = {b["block_id"]: b for b in data["blocks"]}
        assert by_id["blk_1000000000000000001"]["is_anomaly"] is False
        assert by_id["blk_-2000000000000000002"]["is_anomaly"] is True

        lines_resp = client.post("/predict/lines", json={"lines": sample_lines})
        assert lines_resp.status_code == 200
        assert lines_resp.json()["summary"]["total_blocks"] == 2


def test_predict_file_validation_errors(monkeypatch):
    with TestClient(create_app(ARTIFACTS_DIR)) as client:
        bad_ext = client.post(
            "/predict",
            files={"file": ("bad.csv", b"a,b,c", "text/csv")},
        )
        assert bad_ext.status_code == 400

        empty_file = client.post(
            "/predict",
            files={"file": ("empty.log", b"   \n", "text/plain")},
        )
        assert empty_file.status_code == 400

        monkeypatch.setattr(settings, "max_upload_bytes", 100)
        oversized = client.post(
            "/predict",
            files={"file": ("big.log", b"x" * 150, "text/plain")},
        )
        assert oversized.status_code == 413


def test_predict_10000_lines_under_3_seconds():
    # Repeat realistic session lines with distinct block IDs to reach 10,000 lines
    lines: list[str] = []
    for idx in range(770):
        blk = f"blk_{1000000000000000000 + idx}"
        for template_line in NORMAL_BLOCK_LINES:
            lines.append(template_line.replace("blk_1000000000000000001", blk))
            if len(lines) >= 10000:
                break
        if len(lines) >= 10000:
            break

    assert len(lines) == 10000

    with TestClient(create_app(ARTIFACTS_DIR)) as client:
        t0 = time.perf_counter()
        resp = client.post("/predict/lines", json={"lines": lines})
        elapsed = time.perf_counter() - t0
        assert resp.status_code == 200
        assert elapsed < 3.0, f"10,000 lines took {elapsed:.2f}s (SLO < 3.0s)"


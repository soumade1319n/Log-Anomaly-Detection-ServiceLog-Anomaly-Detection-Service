"""Loghub HDFS dataset loader and realistic synthetic session generator."""

from __future__ import annotations

import csv
import random
import re
from collections import defaultdict
from pathlib import Path

BLOCK_ID_RE = re.compile(r"(blk_-?\d+)")
HDFS_HEADER_RE = re.compile(
    r"^\d{6}\s+\d{6}\s+\d+\s+(?:INFO|WARN|ERROR|FATAL|DEBUG)\s+[\w.$]+:\s*(.*)$"
)


def extract_log_content(line: str) -> str:
    """Strip standard HDFS date/time/pid/level/component header if present."""
    stripped = line.strip()
    match = HDFS_HEADER_RE.match(stripped)
    if match:
        return match.group(1).strip()
    return stripped


def extract_block_id(line: str) -> str | None:
    """Extract the first HDFS block ID (blk_...) from a log line."""
    match = BLOCK_ID_RE.search(line)
    return match.group(1) if match else None


def load_real_hdfs_dataset(
    data_dir: Path, max_lines: int | None = None
) -> tuple[list[str], dict[str, int]]:
    """Load HDFS.log lines and anomaly_label.csv block labels from Loghub HDFS_v1."""
    log_path, labels = _load_real_hdfs_labels(data_dir)

    lines: list[str] = []
    with open(log_path, encoding="utf-8", errors="replace") as f:
        for idx, line in enumerate(f):
            if max_lines is not None and idx >= max_lines:
                break
            if line.strip():
                lines.append(line.rstrip("\r\n"))

    return lines, labels


def _load_real_hdfs_labels(data_dir: Path) -> tuple[Path, dict[str, int]]:
    """Locate HDFS.log and load block-level labels from anomaly_label.csv."""
    log_path = data_dir / "HDFS.log"
    label_path = data_dir / "anomaly_label.csv"
    if not label_path.exists():
        alt_label = data_dir / "preprocessed" / "anomaly_label.csv"
        if alt_label.exists():
            label_path = alt_label

    if not log_path.exists() or not label_path.exists():
        raise FileNotFoundError(
            f"Expected HDFS.log and anomaly_label.csv under {data_dir}. "
            "Run ml/download_data.py first or pass --synthetic."
        )

    labels: dict[str, int] = {}
    with open(label_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            blk = row["BlockId"].strip()
            lbl = row["Label"].strip().lower()
            labels[blk] = 1 if lbl in {"anomaly", "1", "true"} else 0

    return log_path, labels


def load_real_hdfs_blocks(
    data_dir: Path,
    max_blocks: int | None = None,
    seed: int = 42,
) -> tuple[dict[str, list[str]], dict[str, int]]:
    """Stream HDFS.log and return block_lines for all (or stratified sampled) blocks."""
    log_path, labels = _load_real_hdfs_labels(data_dir)

    selected_blocks: set[str] | None = None
    if max_blocks is not None and max_blocks < len(labels):
        rng = random.Random(seed)
        pos_blocks = [b for b, y in labels.items() if y == 1]
        neg_blocks = [b for b, y in labels.items() if y == 0]
        pos_ratio = len(pos_blocks) / len(labels)
        n_pos = max(1, min(len(pos_blocks), round(max_blocks * pos_ratio)))
        n_neg = max(1, min(len(neg_blocks), max_blocks - n_pos))
        selected_blocks = set(rng.sample(pos_blocks, n_pos) + rng.sample(neg_blocks, n_neg))

    block_lines: dict[str, list[str]] = defaultdict(list)
    with open(log_path, encoding="utf-8", errors="replace") as f:
        for raw in f:
            match = BLOCK_ID_RE.search(raw)
            if not match:
                continue
            blk = match.group(1)
            if selected_blocks is not None:
                if blk not in selected_blocks:
                    continue
            elif blk not in labels:
                continue
            block_lines[blk].append(raw.rstrip("\r\n"))

    filtered_labels = {blk: labels[blk] for blk in block_lines}
    return dict(block_lines), filtered_labels


def _rand_ip(rng: random.Random) -> str:
    return f"10.25{rng.randint(0, 1)}.{rng.randint(1, 254)}.{rng.randint(1, 254)}"


def _rand_port(rng: random.Random) -> int:
    return rng.choice([50010, 50020, rng.randint(32000, 61000)])


def _rand_block_id(rng: random.Random) -> str:
    val = rng.randint(10**17, 9 * 10**18)
    return f"blk_{-val if rng.random() < 0.5 else val}"


def _fmt_ts(idx: int) -> str:
    sec = idx % 60
    minute = (idx // 60) % 60
    hour = (20 + (idx // 3600)) % 24
    return f"081109 {hour:02d}{minute:02d}{sec:02d} {140 + (idx % 900)}"


def generate_hdfs_dataset(
    num_blocks: int = 5000,
    anomaly_ratio: float = 0.04,
    seed: int = 42,
) -> tuple[list[str], dict[str, int]]:
    """Generate a realistic Loghub-format HDFS dataset with labeled block sessions.

    Follows canonical Loghub HDFS event patterns (allocateBlock, Receiving block,
    PacketResponder terminating, addStoredBlock, Verification, Served, Delete) and
    real failure modes (writeBlock exceptions, Interrupted responders, mirror write
    failures, replication timeouts, unexpected delete errors, missing stored blocks).
    """
    rng = random.Random(seed)
    used_ids: set[str] = set()
    labels: dict[str, int] = {}
    session_lines: list[tuple[int, str]] = []

    num_anomalies = max(1, int(num_blocks * anomaly_ratio))
    anomaly_flags = [1] * num_anomalies + [0] * (num_blocks - num_anomalies)
    rng.shuffle(anomaly_flags)

    tick = 0
    for b_idx, is_anomaly in enumerate(anomaly_flags):
        blk = _rand_block_id(rng)
        while blk in used_ids:
            blk = _rand_block_id(rng)
        used_ids.add(blk)
        labels[blk] = is_anomaly

        src_ip = _rand_ip(rng)
        nodes = [_rand_ip(rng) for _ in range(3)]
        size = rng.choice([67108864, 33554432, rng.randint(1024, 67108864)])
        hdfs_path = f"/user/root/randtxt/_temporary/_task_200811092030_0001_m_{b_idx:06d}_0/part-{b_idx % 200:05d}"
        local_file = f"/mnt/hadoop/dfs/data/current/subdir{rng.randint(1, 64)}/{blk}"
        src_addr = f"/{src_ip}:{_rand_port(rng)}"

        def emit(level: str, component: str, msg: str) -> None:
            nonlocal tick
            tick += rng.randint(1, 3)
            line = f"{_fmt_ts(tick)} {level} {component}: {msg}"
            # Interleave slightly across nearby ticks to resemble real concurrent logs
            session_lines.append((tick + rng.randint(0, 15), line))

        # 1. NameSystem allocateBlock (almost always present)
        emit("INFO", "dfs.FSNamesystem", f"BLOCK* NameSystem.allocateBlock: {hdfs_path} {blk}")

        if is_anomaly == 0:
            # Normal HDFS block write pipeline (3 replicas)
            for node in nodes:
                dest_addr = f"/{node}:{50010}"
                emit(
                    "INFO",
                    "dfs.DataNode$DataXceiver",
                    f"Receiving block {blk} src: {src_addr} dest: {dest_addr}",
                )
            for idx_n, _node in enumerate(nodes):
                emit(
                    "INFO",
                    "dfs.DataNode$PacketResponder",
                    f"PacketResponder {idx_n} for block {blk} terminating",
                )
                emit(
                    "INFO",
                    "dfs.DataNode$DataXceiver",
                    f"Received block {blk} of size {size} from /{src_ip}",
                )
            for node in nodes:
                emit(
                    "INFO",
                    "dfs.FSNamesystem",
                    f"BLOCK* NameSystem.addStoredBlock: blockMap updated: {node}:50010 is added to {blk} size {size}",
                )

            # Optional normal verification / serving / cleanup
            if rng.random() < 0.35:
                emit(
                    "INFO",
                    "dfs.DataBlockScanner",
                    f"Verification succeeded for {blk}",
                )
            if rng.random() < 0.45:
                client_ip = _rand_ip(rng)
                emit(
                    "INFO",
                    "dfs.DataNode$DataXceiver",
                    f"{nodes[0]}:50010 Served block {blk} to /{client_ip}",
                )
            if rng.random() < 0.25:
                emit(
                    "INFO",
                    "dfs.FSNamesystem",
                    f"BLOCK* NameSystem.delete: {blk} is added to invalidSet of {nodes[0]}:50010",
                )
                emit(
                    "INFO",
                    "dfs.FSDataset",
                    f"Deleting block {blk} file {local_file}",
                )
            # Benign transient events that occasionally occur in healthy HDFS blocks
            if rng.random() < 0.03:
                emit(
                    "INFO",
                    "dfs.FSNamesystem",
                    f"BLOCK* NameSystem.addStoredBlock: Redundant addStoredBlock request received for {blk} on {nodes[0]}:50010 size {size}",
                )
            if rng.random() < 0.015:
                emit(
                    "WARN",
                    "dfs.DataNode",
                    f"{nodes[0]}:50010:Failed to transfer {blk} to {nodes[2]}:50010 got java.net.SocketTimeoutException",
                )
        else:
            failure_mode = rng.choice(
                [
                    "write_exception",
                    "serve_exception",
                    "transfer_failure",
                    "replication_timeout",
                    "delete_not_found",
                    "incomplete_pipeline",
                    "silent_under_replicated",
                ]
            )

            emit(
                "INFO",
                "dfs.DataNode$DataXceiver",
                f"Receiving block {blk} src: {src_addr} dest: /{nodes[0]}:50010",
            )

            if failure_mode == "write_exception":
                emit(
                    "INFO",
                    "dfs.DataNode$DataXceiver",
                    f"writeBlock {blk} received exception java.io.IOException: Connection reset by peer",
                )
                emit(
                    "INFO",
                    "dfs.DataNode$PacketResponder",
                    f"PacketResponder 1 for block {blk} Interrupted",
                )
                emit(
                    "WARN",
                    "dfs.DataNode$DataXceiver",
                    f"{nodes[0]}:50010:Exception writing block {blk} to mirror {nodes[1]}:50010",
                )
                emit(
                    "INFO",
                    "dfs.DataNode$DataXceiver",
                    f"Exception in receiveBlock for block {blk} java.io.EOFException",
                )
            elif failure_mode == "serve_exception":
                emit(
                    "INFO",
                    "dfs.DataNode$PacketResponder",
                    f"PacketResponder 0 for block {blk} terminating",
                )
                emit(
                    "INFO",
                    "dfs.FSNamesystem",
                    f"BLOCK* NameSystem.addStoredBlock: blockMap updated: {nodes[0]}:50010 is added to {blk} size {size}",
                )
                emit(
                    "WARN",
                    "dfs.DataNode$DataXceiver",
                    f"{nodes[0]}:50010:Got exception while serving {blk} to /{_rand_ip(rng)}",
                )
            elif failure_mode == "transfer_failure":
                emit(
                    "INFO",
                    "dfs.FSNamesystem",
                    f"BLOCK* ask {nodes[0]}:50010 to replicate {blk} to datanode(s) {nodes[1]}:50010",
                )
                emit(
                    "INFO",
                    "dfs.DataNode",
                    f"{nodes[0]}:50010 Starting thread to transfer block {blk} to {nodes[1]}:50010",
                )
                emit(
                    "WARN",
                    "dfs.DataNode",
                    f"{nodes[0]}:50010:Failed to transfer {blk} to {nodes[1]}:50010 got java.net.SocketTimeoutException",
                )
            elif failure_mode == "replication_timeout":
                emit(
                    "WARN",
                    "dfs.FSNamesystem",
                    f"PendingReplicationMonitor timed out block {blk}",
                )
                emit(
                    "INFO",
                    "dfs.FSNamesystem",
                    f"BLOCK* NameSystem.addStoredBlock: addStoredBlock request received for {blk} on {nodes[1]}:50010 size {size} But it does not belong to any file.",
                )
            elif failure_mode == "delete_not_found":
                emit(
                    "INFO",
                    "dfs.FSNamesystem",
                    f"BLOCK* NameSystem.delete: {blk} is added to invalidSet of {nodes[0]}:50010",
                )
                emit(
                    "WARN",
                    "dfs.FSDataset",
                    f"Unexpected error trying to delete block {blk}. BlockInfo not found in volumeMap.",
                )
            elif failure_mode == "silent_under_replicated":
                # Pipeline drops silently with only 1 stored replica instead of 3
                emit(
                    "INFO",
                    "dfs.DataNode$PacketResponder",
                    f"PacketResponder 0 for block {blk} terminating",
                )
                emit(
                    "INFO",
                    "dfs.DataNode$DataXceiver",
                    f"Received block {blk} of size {size} from /{src_ip}",
                )
                emit(
                    "INFO",
                    "dfs.FSNamesystem",
                    f"BLOCK* NameSystem.addStoredBlock: blockMap updated: {nodes[0]}:50010 is added to {blk} size {size}",
                )
            else:  # incomplete_pipeline
                emit(
                    "INFO",
                    "dfs.DataNode$PacketResponder",
                    f"PacketResponder 0 for block {blk} Interrupted",
                )
                emit(
                    "INFO",
                    "dfs.DataNode$PacketResponder",
                    f"PacketResponder 0 for block {blk} Exception java.io.EOFException",
                )
                emit(
                    "INFO",
                    "dfs.FSNamesystem",
                    f"BLOCK* NameSystem.addStoredBlock: Redundant addStoredBlock request received for {blk} on {nodes[0]}:50010 size {size}",
                )

    session_lines.sort(key=lambda item: item[0])
    lines = [line for _, line in session_lines]
    return lines, labels


def group_lines_by_block(lines: list[str]) -> dict[str, list[str]]:
    """Group raw lines by their HDFS block ID."""
    grouped: dict[str, list[str]] = defaultdict(list)
    for line in lines:
        blk = extract_block_id(line)
        if blk:
            grouped[blk].append(line)
    return dict(grouped)


"""HDFS log parser reusing Drain3 templates learned during training."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from drain3 import TemplateMiner
from drain3.file_persistence import FilePersistence
from drain3.masking import MaskingInstruction
from drain3.template_miner_config import TemplateMinerConfig

BLOCK_ID_RE = re.compile(r"(blk_-?\d+)")
HDFS_HEADER_RE = re.compile(
    r"^\d{6}\s+\d{6}\s+\d+\s+(?:INFO|WARN|ERROR|FATAL|DEBUG)\s+[\w.$]+:\s*(.*)$"
)


def extract_block_id(line: str) -> str | None:
    """Extract the first HDFS block ID (blk_...) from a log line."""
    match = BLOCK_ID_RE.search(line)
    return match.group(1) if match else None


def extract_log_content(line: str) -> str:
    """Strip standard HDFS date/time/pid/level/component prefix if present."""
    stripped = line.strip()
    match = HDFS_HEADER_RE.match(stripped)
    if match:
        return match.group(1).strip()
    return stripped


@dataclass
class ParseResult:
    block_event_counts: dict[str, Counter[str]]
    block_line_counts: Counter[str]
    template_counts: Counter[str]
    total_lines: int
    parsed_lines: int
    unmatched_lines: int
    lines_without_block_id: int


class HDFSLogParser:
    """Read-only Drain3 log parser initialized from trained artifacts."""

    def __init__(self, artifacts_dir: Path) -> None:
        state_path = artifacts_dir / "drain3_state.bin"
        config_path = artifacts_dir / "drain3_config.json"
        templates_path = artifacts_dir / "templates.json"

        if not state_path.exists():
            raise FileNotFoundError(f"Missing Drain3 state artifact: {state_path}")
        if not config_path.exists():
            raise FileNotFoundError(f"Missing Drain3 config artifact: {config_path}")
        if not templates_path.exists():
            raise FileNotFoundError(f"Missing templates artifact: {templates_path}")

        with open(config_path, encoding="utf-8") as f:
            cfg_data = json.load(f)

        config = TemplateMinerConfig()
        config.drain_depth = int(cfg_data["depth"])
        config.drain_sim_th = float(cfg_data["sim_th"])
        config.drain_max_children = int(cfg_data["max_children"])
        config.drain_extra_delimiters = list(cfg_data.get("extra_delimiters", []))
        config.masking_instructions = [
            MaskingInstruction(rule["regex_pattern"], rule["mask_with"])
            for rule in cfg_data.get("masking_rules", [])
        ]

        persistence = FilePersistence(str(state_path))
        self.miner = TemplateMiner(persistence_handler=persistence, config=config)
        # Ensure inference remains strictly read-only and never overwrites state
        self.miner.persistence_handler = None

        with open(templates_path, encoding="utf-8") as f:
            templates_list = json.load(f)

        self.template_map: dict[str, str] = {
            item["event_id"]: item["template"] for item in templates_list
        }

    @property
    def num_templates(self) -> int:
        return len(self.template_map)

    def parse_lines(self, lines: Iterable[str]) -> ParseResult:
        """Parse lines into learned templates and group event counts by block ID."""
        block_event_counts: dict[str, Counter[str]] = defaultdict(Counter)
        block_line_counts: Counter[str] = Counter()
        template_counts: Counter[str] = Counter()

        total_lines = 0
        parsed_lines = 0
        unmatched_lines = 0
        lines_without_block_id = 0

        for raw_line in lines:
            stripped = raw_line.strip()
            if not stripped:
                continue
            total_lines += 1

            block_id = extract_block_id(stripped)
            if block_id is None:
                lines_without_block_id += 1
                continue

            block_line_counts[block_id] += 1
            content = extract_log_content(stripped)
            cluster = self.miner.match(content)
            if cluster is None:
                unmatched_lines += 1
                continue

            event_id = f"E{cluster.cluster_id}"
            block_event_counts[block_id][event_id] += 1
            template_counts[event_id] += 1
            parsed_lines += 1

        return ParseResult(
            block_event_counts=dict(block_event_counts),
            block_line_counts=block_line_counts,
            template_counts=template_counts,
            total_lines=total_lines,
            parsed_lines=parsed_lines,
            unmatched_lines=unmatched_lines,
            lines_without_block_id=lines_without_block_id,
        )


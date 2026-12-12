"""Append-only, source-labelled assessment observations."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HISTORY_PATH = Path(__file__).resolve().parent.parent / "data" / "assessment_history.jsonl"
METRICS = ("rvi_score", "i_sanitation", "i_energy", "i_education", "i_marginalization")


def append_observation(props: dict[str, Any], source: str, observed_at: str | None = None) -> None:
    record = {
        "siruta": int(props["siruta"]),
        "uat_name": props.get("uat_name"),
        "county": props.get("county"),
        "observed_at": observed_at or datetime.now(timezone.utc).isoformat(),
        "source": source,
        "assessment_status": props.get("assessment_status", "UNAVAILABLE"),
        **{metric: props.get(metric) for metric in METRICS},
    }
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with HISTORY_PATH.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")


def get_history(siruta: int) -> list[dict[str, Any]]:
    if not HISTORY_PATH.exists():
        return []
    records = []
    with HISTORY_PATH.open("r", encoding="utf-8") as stream:
        for line in stream:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("siruta") == siruta:
                records.append(record)
    return sorted(records, key=lambda item: item["observed_at"])

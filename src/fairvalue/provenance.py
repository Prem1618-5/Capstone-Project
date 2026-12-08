"""Provenance logging: every source file and every dropped row is recorded.

Exit check from the proposal (Phase 1): raw rows == kept rows + dropped rows by reason.
`ProvenanceLog.assert_balanced()` enforces it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


@dataclass
class SourceRecord:
    name: str
    path: str
    url: str | None
    sha256: str
    bytes: int
    recorded_at: str


@dataclass
class DropRecord:
    stage: str
    reason: str
    rows: int


@dataclass
class ProvenanceLog:
    rows_in: int = 0
    sources: list[SourceRecord] = field(default_factory=list)
    drops: list[DropRecord] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    rows_out: int | None = None

    # -- sources -------------------------------------------------------------
    def add_source(self, name: str, path: Path, url: str | None = None, checksum: bool = True) -> None:
        path = Path(path)
        self.sources.append(
            SourceRecord(
                name=name,
                path=str(path.name),
                url=url,
                sha256=sha256_file(path) if checksum else "skipped",
                bytes=path.stat().st_size,
                recorded_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            )
        )

    # -- drops ---------------------------------------------------------------
    def drop(self, df: pd.DataFrame, mask: pd.Series, stage: str, reason: str) -> pd.DataFrame:
        """Remove rows where `mask` is True and log how many went, and why."""
        mask = mask.fillna(False).astype(bool)
        n = int(mask.sum())
        self.drops.append(DropRecord(stage=stage, reason=reason, rows=n))
        return df.loc[~mask].copy()

    def note(self, text: str) -> None:
        self.notes.append(text)

    def dropped_total(self) -> int:
        return sum(d.rows for d in self.drops)

    def assert_balanced(self, rows_out: int) -> None:
        self.rows_out = rows_out
        if self.rows_in != rows_out + self.dropped_total():
            raise AssertionError(
                f"Provenance imbalance: in={self.rows_in} out={rows_out} dropped={self.dropped_total()}"
            )

    # -- output --------------------------------------------------------------
    def summary_frame(self) -> pd.DataFrame:
        return pd.DataFrame([asdict(d) for d in self.drops])

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "rows_in": self.rows_in,
            "rows_out": self.rows_out,
            "dropped_total": self.dropped_total(),
            "sources": [asdict(s) for s in self.sources],
            "drops": [asdict(d) for d in self.drops],
            "notes": self.notes,
        }
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        path.with_suffix(".md").write_text(self.to_markdown(), encoding="utf-8")

    def to_markdown(self) -> str:
        lines = ["# Provenance log", "", f"- Raw rows read: **{self.rows_in:,}**"]
        if self.rows_out is not None:
            lines.append(f"- Rows kept: **{self.rows_out:,}**")
        lines += [f"- Rows dropped: **{self.dropped_total():,}**", "", "## Drops by stage and reason", ""]
        lines += ["| Stage | Reason | Rows |", "|---|---|---:|"]
        lines += [f"| {d.stage} | {d.reason} | {d.rows:,} |" for d in self.drops]
        lines += ["", "## Sources", "", "| Name | File | Bytes | SHA-256 (first 16) |", "|---|---|---:|---|"]
        lines += [f"| {s.name} | {s.path} | {s.bytes:,} | `{s.sha256[:16]}` |" for s in self.sources]
        if self.notes:
            lines += ["", "## Notes", ""] + [f"- {n}" for n in self.notes]
        return "\n".join(lines) + "\n"

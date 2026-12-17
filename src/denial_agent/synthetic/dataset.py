"""Dataset container: typed rows per table, JSONL persistence and content checksums.

Operational tables and ground truth are written to separate directories:
    <dataset>/operational/<schema>.<table>.jsonl
    <dataset>/eval_truth/<table>.jsonl
    <dataset>/manifest.json
Rows hold Python values (UUID, date, datetime, Decimal, list, dict). On read, values are
re-typed from the SQLAlchemy column types so validation and loading see identical data.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import ARRAY, Boolean, Date, DateTime, Integer, Numeric, SmallInteger, Table
from sqlalchemy import BigInteger as SABigInteger
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from denial_agent.persistence.models import Base
from denial_agent.persistence.models.base import EVAL_TRUTH

Row = dict[str, Any]


def _json_default(value: Any) -> Any:
    if isinstance(value, uuid.UUID | Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    raise TypeError(f"cannot serialise {type(value).__name__}")


def _coerce(column_type: Any, value: Any) -> Any:  # noqa: PLR0911 - one return per column type
    if value is None:
        return None
    if isinstance(column_type, PG_UUID):
        return value if isinstance(value, uuid.UUID) else uuid.UUID(value)
    if isinstance(column_type, DateTime):
        return value if isinstance(value, datetime) else datetime.fromisoformat(value)
    if isinstance(column_type, Date):
        return value if isinstance(value, date) else date.fromisoformat(value)
    if isinstance(column_type, Numeric):
        return value if isinstance(value, Decimal) else Decimal(str(value))
    if isinstance(column_type, Integer | SmallInteger | SABigInteger):
        return int(value)
    if isinstance(column_type, Boolean):
        return bool(value)
    if isinstance(column_type, ARRAY):
        return [_coerce(column_type.item_type, item) for item in value]
    if isinstance(column_type, JSONB):
        return value
    return value


def table_for(name: str) -> Table:
    return Base.metadata.tables[name]


def is_truth_table(name: str) -> bool:
    return name.startswith(f"{EVAL_TRUTH}.")


@dataclass
class Dataset:
    name: str
    seed: int
    size_name: str
    tables: dict[str, list[Row]] = field(default_factory=dict)

    def add(self, table: str, row: Row) -> Row:
        if table not in Base.metadata.tables:
            raise KeyError(f"unknown table {table}")
        self.tables.setdefault(table, []).append(row)
        return row

    def rows(self, table: str) -> list[Row]:
        return self.tables.get(table, [])

    def counts(self) -> dict[str, int]:
        return {name: len(rows) for name, rows in sorted(self.tables.items())}

    # ------------------------------------------------------------------ persistence
    def _serialise(self, table: str) -> list[str]:
        columns = [c.name for c in table_for(table).columns]
        lines = []
        for row in self.tables[table]:
            ordered = {c: row[c] for c in columns if c in row}
            lines.append(json.dumps(ordered, default=_json_default, sort_keys=False))
        return lines

    def content_sha256(self) -> str:
        digest = hashlib.sha256()
        for table in sorted(self.tables):
            digest.update(table.encode())
            for line in self._serialise(table):
                digest.update(line.encode())
                digest.update(b"\n")
        return digest.hexdigest()

    def write(self, directory: Path, extra_manifest: dict[str, Any] | None = None) -> Path:
        (directory / "operational").mkdir(parents=True, exist_ok=True)
        (directory / "eval_truth").mkdir(parents=True, exist_ok=True)
        files: dict[str, str] = {}
        for table in sorted(self.tables):
            if is_truth_table(table):
                path = directory / "eval_truth" / f"{table.split('.', 1)[1]}.jsonl"
            else:
                path = directory / "operational" / f"{table}.jsonl"
            path.write_text("\n".join(self._serialise(table)) + "\n", encoding="utf-8")
            files[table] = str(path.relative_to(directory))
        manifest = {
            "dataset_name": self.name,
            "seed": self.seed,
            "size_name": self.size_name,
            "content_sha256": self.content_sha256(),
            "row_counts": self.counts(),
            "files": files,
            **(extra_manifest or {}),
        }
        (directory / "manifest.json").write_text(
            json.dumps(manifest, indent=2, default=_json_default), encoding="utf-8"
        )
        return directory

    @classmethod
    def read(cls, directory: Path, *, include_truth: bool = True) -> Dataset:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        dataset = cls(manifest["dataset_name"], manifest["seed"], manifest["size_name"])
        for table, relative in manifest["files"].items():
            if is_truth_table(table) and not include_truth:
                continue
            sa_table = table_for(table)
            types = {c.name: c.type for c in sa_table.columns}
            rows: list[Row] = []
            for line in (directory / relative).read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                raw = json.loads(line)
                rows.append({k: _coerce(types[k], v) for k, v in raw.items()})
            dataset.tables[table] = rows
        return dataset


def manifest_of(directory: Path) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    return loaded


def iter_tables_in_dependency_order(names: Iterable[str]) -> list[str]:
    wanted = set(names)
    return [t.fullname for t in Base.metadata.sorted_tables if t.fullname in wanted]

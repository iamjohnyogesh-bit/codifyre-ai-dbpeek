"""Look inside a SQLite database file without changing it."""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence


class DbError(Exception):
    """Raised when the file cannot be opened as a SQLite database."""


@dataclass
class Column:
    name: str
    type: str
    not_null: bool
    default: Optional[str]
    primary_key: bool

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "type": self.type,
            "not_null": self.not_null,
            "default": self.default,
            "primary_key": self.primary_key,
        }


@dataclass
class Index:
    name: str
    unique: bool
    columns: List[str]

    def to_dict(self) -> dict:
        return {"name": self.name, "unique": self.unique, "columns": list(self.columns)}


@dataclass
class ForeignKey:
    table: str
    from_column: str
    to_column: str

    def to_dict(self) -> dict:
        return {"table": self.table, "from": self.from_column, "to": self.to_column}


@dataclass
class TableInfo:
    name: str
    kind: str
    rows: Optional[int]
    columns: List[Column] = field(default_factory=list)
    indexes: List[Index] = field(default_factory=list)
    foreign_keys: List[ForeignKey] = field(default_factory=list)
    sample: List[Dict[str, Any]] = field(default_factory=list)
    sample_error: Optional[str] = None

    @property
    def column_count(self) -> int:
        return len(self.columns)

    @property
    def primary_key(self) -> List[str]:
        return [column.name for column in self.columns if column.primary_key]

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "kind": self.kind,
            "rows": self.rows,
            "columns": [column.to_dict() for column in self.columns],
            "indexes": [index.to_dict() for index in self.indexes],
            "foreign_keys": [key.to_dict() for key in self.foreign_keys],
            "primary_key": self.primary_key,
            "sample": self.sample,
        }


@dataclass
class DbInfo:
    path: str
    size_bytes: int
    page_size: int
    page_count: int
    sqlite_version: str
    tables: List[TableInfo] = field(default_factory=list)
    integrity: str = "unknown"
    foreign_key_violations: int = 0
    errors: List[str] = field(default_factory=list)

    @property
    def table_count(self) -> int:
        return len([table for table in self.tables if table.kind == "table"])

    @property
    def view_count(self) -> int:
        return len([table for table in self.tables if table.kind == "view"])

    @property
    def total_rows(self) -> int:
        return sum(table.rows or 0 for table in self.tables if table.kind == "table")

    @property
    def ok(self) -> bool:
        return self.integrity == "ok" and not self.errors

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "size_bytes": self.size_bytes,
            "page_size": self.page_size,
            "page_count": self.page_count,
            "sqlite_version": self.sqlite_version,
            "tables": [table.to_dict() for table in self.tables],
            "integrity": self.integrity,
            "foreign_key_violations": self.foreign_key_violations,
            "errors": list(self.errors),
        }


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _column(rows: Sequence[Sequence[Any]]) -> List[Column]:
    columns: List[Column] = []
    for row in rows:
        # PRAGMA table_info: cid, name, type, notnull, dflt_value, pk
        columns.append(
            Column(
                name=str(row[1]),
                type=str(row[2] or ""),
                not_null=bool(row[3]),
                default=None if row[4] is None else str(row[4]),
                primary_key=bool(row[5]),
            )
        )
    return columns


def _indexes(connection: sqlite3.Connection, table: str) -> List[Index]:
    indexes: List[Index] = []
    for row in connection.execute(f"PRAGMA index_list({_quote(table)})").fetchall():
        # seq, name, unique, origin, partial
        name = str(row[1])
        unique = bool(row[2])
        columns = [
            str(info[2])
            for info in connection.execute(f"PRAGMA index_info({_quote(name)})").fetchall()
            if info[2] is not None
        ]
        indexes.append(Index(name=name, unique=unique, columns=columns))
    return indexes


def _foreign_keys(connection: sqlite3.Connection, table: str) -> List[ForeignKey]:
    keys: List[ForeignKey] = []
    for row in connection.execute(f"PRAGMA foreign_key_list({_quote(table)})").fetchall():
        # id, seq, table, from, to, on_update, on_delete, match
        keys.append(ForeignKey(table=str(row[2]), from_column=str(row[3]), to_column=str(row[4] or "")))
    return keys


def _rows(connection: sqlite3.Connection, table: str) -> Optional[int]:
    try:
        return int(connection.execute(f"SELECT COUNT(*) FROM {_quote(table)}").fetchone()[0])
    except sqlite3.Error:
        return None


def _sample(connection: sqlite3.Connection, table: str, limit: int) -> List[Dict[str, Any]]:
    if limit <= 0:
        return []
    cursor = connection.execute(f"SELECT * FROM {_quote(table)} LIMIT ?", (limit,))
    names = [description[0] for description in cursor.description or []]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def inspect_db(path: str, sample_limit: int = 5, table_filter: Optional[str] = None) -> DbInfo:
    """Inspect a SQLite database. Opens read-only, so the file is never modified."""
    if not os.path.exists(path):
        raise DbError(f"no such file: {path}")
    if os.path.isdir(path):
        raise DbError(f"not a file: {path}")

    uri = f"file:{os.path.abspath(path)}?mode=ro"
    try:
        connection = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as error:
        raise DbError(f"cannot open {path}: {error}") from error

    try:
        try:
            page_size = int(connection.execute("PRAGMA page_size").fetchone()[0])
            page_count = int(connection.execute("PRAGMA page_count").fetchone()[0])
        except sqlite3.DatabaseError as error:
            raise DbError(f"{path} does not look like a SQLite database: {error}") from error
        info = DbInfo(
            path=path,
            size_bytes=os.path.getsize(path),
            page_size=page_size,
            page_count=page_count,
            sqlite_version=sqlite3.sqlite_version,
        )

        try:
            entries = connection.execute(
                "SELECT name, type FROM sqlite_master "
                "WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' ORDER BY type DESC, name"
            ).fetchall()
        except sqlite3.DatabaseError as error:
            raise DbError(f"{path} does not look like a SQLite database: {error}") from error

        for name, kind in entries:
            name = str(name)
            if table_filter and name != table_filter:
                continue
            table = TableInfo(name=name, kind=str(kind), rows=None)
            try:
                table.columns = _column(connection.execute(f"PRAGMA table_info({_quote(name)})").fetchall())
                table.indexes = _indexes(connection, name)
                table.foreign_keys = _foreign_keys(connection, name)
                table.rows = _rows(connection, name)
                table.sample = _sample(connection, name, sample_limit)
            except sqlite3.Error as error:
                table.sample_error = str(error)
                info.errors.append(f"{name}: {error}")
            info.tables.append(table)

        if table_filter and not info.tables:
            raise DbError(f"no table or view named {table_filter!r}")

        try:
            result = connection.execute("PRAGMA integrity_check").fetchone()
            info.integrity = str(result[0]) if result else "unknown"
        except sqlite3.Error as error:
            info.integrity = "unknown"
            info.errors.append(f"integrity check failed: {error}")

        try:
            info.foreign_key_violations = len(connection.execute("PRAGMA foreign_key_check").fetchall())
        except sqlite3.Error:
            info.foreign_key_violations = 0
        return info
    finally:
        connection.close()

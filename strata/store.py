"""SQLite-backed state store for Rooth Strata."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Generator, Optional

from strata.models import AuditEntry, DriftItem, Resource


class StrataStore:
    """Persistent SQLite store for resources, drift items, and audit log."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.executescript("""
                CREATE TABLE IF NOT EXISTS resources (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    resource_type TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    region TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    config TEXT NOT NULL DEFAULT '{}',
                    tags TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT,
                    last_modified TEXT,
                    last_traffic TEXT,
                    cost_per_month REAL DEFAULT 0.0,
                    environment TEXT DEFAULT 'unknown',
                    owner TEXT DEFAULT 'unknown',
                    iac_managed INTEGER DEFAULT 0,
                    arn TEXT DEFAULT '',
                    snapshot_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS drift_items (
                    id TEXT PRIMARY KEY,
                    resource_id TEXT NOT NULL,
                    resource_name TEXT NOT NULL,
                    resource_type TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    drift_type TEXT NOT NULL,
                    live_config TEXT NOT NULL DEFAULT '{}',
                    iac_config TEXT NOT NULL DEFAULT '{}',
                    diff_fields TEXT NOT NULL DEFAULT '[]',
                    detected_at TEXT NOT NULL,
                    changed_by TEXT DEFAULT 'unknown',
                    risk_level TEXT DEFAULT 'low',
                    auto_fixable INTEGER DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS audit_log (
                    id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    action TEXT NOT NULL,
                    resource_id TEXT NOT NULL,
                    resource_name TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT '{}',
                    dry_run INTEGER DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS idx_resources_type ON resources(resource_type);
                CREATE INDEX IF NOT EXISTS idx_resources_provider ON resources(provider);
                CREATE INDEX IF NOT EXISTS idx_drift_resource ON drift_items(resource_id);
                CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp);
                """)

    @contextmanager
    def _tx(self) -> Generator[sqlite3.Connection, None, None]:
        with self._conn:
            yield self._conn

    # ── Resources ──────────────────────────────────────────────────────────

    def upsert_resource(self, resource: Resource) -> None:
        now = datetime.utcnow().isoformat()
        with self._tx() as conn:
            conn.execute(
                """
                INSERT INTO resources
                    (id, name, resource_type, provider, region, account_id, status,
                     config, tags, created_at, last_modified, last_traffic,
                     cost_per_month, environment, owner, iac_managed, arn, snapshot_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name, status=excluded.status,
                    config=excluded.config, tags=excluded.tags,
                    last_modified=excluded.last_modified,
                    last_traffic=excluded.last_traffic,
                    cost_per_month=excluded.cost_per_month,
                    environment=excluded.environment, owner=excluded.owner,
                    iac_managed=excluded.iac_managed, snapshot_at=excluded.snapshot_at
                """,
                (
                    resource.id,
                    resource.name,
                    resource.resource_type,
                    resource.provider.value,
                    resource.region,
                    resource.account_id,
                    resource.status.value,
                    json.dumps(resource.config),
                    json.dumps([{"key": t.key, "value": t.value} for t in resource.tags]),
                    resource.created_at.isoformat() if resource.created_at else None,
                    resource.last_modified.isoformat() if resource.last_modified else None,
                    resource.last_traffic.isoformat() if resource.last_traffic else None,
                    resource.cost_per_month,
                    resource.environment,
                    resource.owner,
                    int(resource.iac_managed),
                    resource.arn,
                    now,
                ),
            )

    def get_resources(
        self,
        provider: Optional[str] = None,
        resource_type: Optional[str] = None,
        environment: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        query = "SELECT * FROM resources WHERE 1=1"
        params: list[Any] = []
        if provider:
            query += " AND provider=?"
            params.append(provider)
        if resource_type:
            query += " AND resource_type=?"
            params.append(resource_type)
        if environment:
            query += " AND environment=?"
            params.append(environment)
        rows = self._conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def count_resources(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM resources").fetchone()[0]

    # ── Drift Items ─────────────────────────────────────────────────────────

    def upsert_drift(self, item: DriftItem) -> None:
        with self._tx() as conn:
            conn.execute(
                """
                INSERT INTO drift_items
                    (id, resource_id, resource_name, resource_type, provider,
                     drift_type, live_config, iac_config, diff_fields,
                     detected_at, changed_by, risk_level, auto_fixable)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    drift_type=excluded.drift_type,
                    live_config=excluded.live_config,
                    diff_fields=excluded.diff_fields,
                    detected_at=excluded.detected_at
                """,
                (
                    item.id,
                    item.resource_id,
                    item.resource_name,
                    item.resource_type,
                    item.provider.value,
                    item.drift_type.value,
                    json.dumps(item.live_config),
                    json.dumps(item.iac_config),
                    json.dumps(item.diff_fields),
                    item.detected_at.isoformat(),
                    item.changed_by,
                    item.risk_level.value,
                    int(item.auto_fixable),
                ),
            )

    def get_drift_items(self) -> list[dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM drift_items ORDER BY detected_at DESC").fetchall()
        return [dict(r) for r in rows]

    def count_drift(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM drift_items").fetchone()[0]

    # ── Audit Log ───────────────────────────────────────────────────────────

    def append_audit(self, entry: AuditEntry) -> None:
        with self._tx() as conn:
            conn.execute(
                """
                INSERT INTO audit_log
                    (id, timestamp, action, resource_id, resource_name,
                     actor, outcome, details, dry_run)
                VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (
                    entry.id,
                    entry.timestamp.isoformat(),
                    entry.action,
                    entry.resource_id,
                    entry.resource_name,
                    entry.actor,
                    entry.outcome,
                    json.dumps(entry.details),
                    int(entry.dry_run),
                ),
            )

    def get_audit_log(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        self._conn.close()

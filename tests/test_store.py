"""Tests for the SQLite store."""

import pytest

from strata.models import AuditEntry, DriftItem, DriftType, Provider, RiskLevel
from strata.store import StrataStore


class TestStrataStore:
    def test_upsert_and_get_resource(self, store, sample_resource):
        store.upsert_resource(sample_resource)
        rows = store.get_resources()
        assert len(rows) == 1
        assert rows[0]["id"] == sample_resource.id

    def test_upsert_resource_updates(self, store, sample_resource):
        store.upsert_resource(sample_resource)
        sample_resource.environment = "production"
        store.upsert_resource(sample_resource)
        rows = store.get_resources()
        assert len(rows) == 1
        assert rows[0]["environment"] == "production"

    def test_get_resources_filter_provider(self, store, sample_resource):
        store.upsert_resource(sample_resource)
        rows = store.get_resources(provider="mock")
        assert len(rows) == 1
        rows_aws = store.get_resources(provider="aws")
        assert len(rows_aws) == 0

    def test_get_resources_filter_type(self, store, sample_resource):
        store.upsert_resource(sample_resource)
        rows = store.get_resources(resource_type="aws_instance")
        assert len(rows) == 1

    def test_count_resources(self, store, sample_resource):
        assert store.count_resources() == 0
        store.upsert_resource(sample_resource)
        assert store.count_resources() == 1

    def test_upsert_and_get_drift(self, store, sample_drift_item):
        store.upsert_drift(sample_drift_item)
        rows = store.get_drift_items()
        assert len(rows) == 1
        assert rows[0]["resource_id"] == sample_drift_item.resource_id

    def test_count_drift(self, store, sample_drift_item):
        assert store.count_drift() == 0
        store.upsert_drift(sample_drift_item)
        assert store.count_drift() == 1

    def test_append_and_get_audit(self, store):
        entry = AuditEntry(
            action="test_action",
            resource_id="r-001",
            resource_name="test-resource",
            actor="test-actor",
            outcome="success",
            details={"key": "value"},
            dry_run=True,
        )
        store.append_audit(entry)
        rows = store.get_audit_log()
        assert len(rows) == 1
        assert rows[0]["action"] == "test_action"
        assert rows[0]["dry_run"] == 1

    def test_audit_log_limit(self, store):
        for i in range(10):
            entry = AuditEntry(action=f"action_{i}", resource_id=f"r-{i}", resource_name=f"res-{i}")
            store.append_audit(entry)
        rows = store.get_audit_log(limit=5)
        assert len(rows) == 5

    def test_multiple_resources(self, store, resources):
        for r in resources:
            store.upsert_resource(r)
        assert store.count_resources() == len(resources)

    def test_close(self, store):
        store.close()  # Should not raise

"""Tests for resource discovery."""

import pytest

from strata.graph.connectors import MockConnector
from strata.graph.discovery import ResourceDiscovery


class TestResourceDiscovery:
    def test_discover_returns_resources(self, discovery):
        assert len(discovery.resources) >= 8

    def test_discover_classifies_environment(self, discovery):
        prod = discovery.get_by_environment("production")
        assert len(prod) >= 3

    def test_discover_classifies_owner(self, discovery):
        resources = discovery.resources
        with_owner = [r for r in resources if r.owner != "unknown"]
        assert len(with_owner) >= 5

    def test_get_orphaned(self, discovery):
        orphaned = discovery.get_orphaned(14)
        assert len(orphaned) >= 2

    def test_get_orphaned_strict(self, discovery):
        # With 0 days, almost everything is orphaned
        orphaned = discovery.get_orphaned(0)
        assert len(orphaned) >= 1

    def test_get_by_environment(self, discovery):
        prod = discovery.get_by_environment("production")
        assert all(r.environment == "production" for r in prod)

    def test_get_by_type(self, discovery):
        ec2 = discovery.get_by_type("aws_instance")
        assert all(r.resource_type == "aws_instance" for r in ec2)

    def test_get_untagged(self, discovery):
        untagged = discovery.get_untagged()
        assert all(not r.tags for r in untagged)

    def test_get_unmanaged(self, discovery):
        unmanaged = discovery.get_unmanaged()
        assert all(not r.iac_managed for r in unmanaged)
        assert len(unmanaged) >= 3

    def test_summary(self, discovery):
        summary = discovery.summary()
        assert isinstance(summary, dict)
        assert "aws_instance" in summary
        assert summary["aws_instance"] >= 1

    def test_resources_property(self, discovery):
        r1 = discovery.resources
        r2 = discovery.resources
        assert r1 == r2  # Same list

    def test_classify_env_from_tag(self):
        from strata.models import Provider, Resource, Tag

        connector = MockConnector()
        d = ResourceDiscovery(connector)
        resources = connector.list_resources()
        classified = [d._classify(r) for r in resources]
        prod = [r for r in classified if r.environment == "production"]
        assert len(prod) >= 3

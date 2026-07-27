"""Tests for cloud connectors."""

import pytest

from strata.graph.connectors import (
    AWSConnector,
    AzureConnector,
    GCPConnector,
    MockConnector,
    get_connector,
)
from strata.models import Provider, ResourceStatus


class TestMockConnector:
    def test_test_connection(self, mock_connector):
        assert mock_connector.test_connection() is True

    def test_list_resources_returns_all(self, mock_connector):
        resources = mock_connector.list_resources()
        assert len(resources) >= 8

    def test_list_resources_filter_by_type(self, mock_connector):
        ec2 = mock_connector.list_resources(["aws_instance"])
        assert all(r.resource_type == "aws_instance" for r in ec2)
        assert len(ec2) >= 1

    def test_list_resources_multiple_types(self, mock_connector):
        results = mock_connector.list_resources(["aws_instance", "aws_s3_bucket"])
        types = {r.resource_type for r in results}
        assert "aws_instance" in types
        assert "aws_s3_bucket" in types

    def test_get_resource_found(self, mock_connector):
        resources = mock_connector.list_resources()
        rid = resources[0].id
        found = mock_connector.get_resource(rid)
        assert found is not None
        assert found.id == rid

    def test_get_resource_not_found(self, mock_connector):
        assert mock_connector.get_resource("nonexistent-id") is None

    def test_get_account_id(self, mock_connector):
        assert mock_connector.get_account_id() == "123456789012"

    def test_resources_have_tags(self, mock_connector):
        resources = mock_connector.list_resources()
        tagged = [r for r in resources if r.tags]
        assert len(tagged) >= 5

    def test_resources_have_costs(self, mock_connector):
        resources = mock_connector.list_resources()
        with_cost = [r for r in resources if r.cost_per_month > 0]
        assert len(with_cost) >= 5

    def test_resources_have_environments(self, mock_connector):
        resources = mock_connector.list_resources()
        envs = {r.environment for r in resources}
        assert "production" in envs
        assert "staging" in envs

    def test_security_group_violation_present(self, mock_connector):
        sgs = mock_connector.list_resources(["aws_security_group"])
        assert len(sgs) >= 1
        sg = sgs[0]
        ingress = sg.config.get("ingress", [])
        assert any("0.0.0.0/0" in rule.get("cidr_blocks", []) for rule in ingress)

    def test_orphaned_resource_present(self, mock_connector):
        resources = mock_connector.list_resources()
        orphaned = [r for r in resources if r.is_orphaned(14)]
        assert len(orphaned) >= 2


class TestGetConnector:
    def test_get_mock_connector(self):
        c = get_connector(Provider.MOCK)
        assert isinstance(c, MockConnector)

    def test_get_aws_connector(self):
        c = get_connector(Provider.AWS, profile="default", region="us-east-1")
        assert isinstance(c, AWSConnector)

    def test_get_gcp_connector(self):
        c = get_connector(Provider.GCP, project_id="my-project")
        assert isinstance(c, GCPConnector)

    def test_get_azure_connector(self):
        c = get_connector(Provider.AZURE, subscription_id="sub-123")
        assert isinstance(c, AzureConnector)

    def test_unknown_provider_raises(self):
        from strata.exceptions import CloudConnectorError

        with pytest.raises((CloudConnectorError, KeyError, Exception)):
            get_connector("unknown_provider")  # type: ignore

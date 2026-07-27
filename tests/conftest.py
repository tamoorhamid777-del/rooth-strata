"""Shared test fixtures for Rooth Strata."""

from datetime import datetime, timedelta

import pytest

from strata.graph.connectors import MockConnector
from strata.graph.dag import CloudStateGraph
from strata.graph.discovery import ResourceDiscovery
from strata.models import (
    AuditEntry,
    Dependency,
    DriftItem,
    DriftType,
    Provider,
    Resource,
    ResourceStatus,
    RiskLevel,
    Tag,
)
from strata.store import StrataStore


@pytest.fixture
def mock_connector():
    return MockConnector()


@pytest.fixture
def discovery(mock_connector):
    d = ResourceDiscovery(mock_connector)
    d.discover()
    return d


@pytest.fixture
def resources(mock_connector):
    return mock_connector.list_resources()


@pytest.fixture
def graph(resources):
    g = CloudStateGraph()
    g.build(resources)
    return g


@pytest.fixture
def store():
    return StrataStore(":memory:")


@pytest.fixture
def sample_resource():
    return Resource(
        id="test-resource-001",
        name="test-ec2",
        resource_type="aws_instance",
        provider=Provider.MOCK,
        region="us-east-1",
        account_id="123456789012",
        status=ResourceStatus.ACTIVE,
        config={"instance_type": "t3.micro", "ami": "ami-0000"},
        tags=[Tag("env", "staging"), Tag("owner", "test-team")],
        created_at=datetime.utcnow() - timedelta(days=30),
        last_traffic=datetime.utcnow() - timedelta(days=20),
        cost_per_month=10.0,
        environment="staging",
        owner="test-team",
        iac_managed=False,
    )


@pytest.fixture
def sample_drift_item():
    return DriftItem(
        resource_id="test-resource-001",
        resource_name="test-ec2",
        resource_type="aws_instance",
        provider=Provider.MOCK,
        drift_type=DriftType.NEW,
        live_config={"instance_type": "t3.micro"},
        iac_config={},
        diff_fields=["instance_type"],
        risk_level=RiskLevel.MEDIUM,
    )

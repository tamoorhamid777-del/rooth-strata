"""Resource Discovery engine — enumerate and classify cloud resources."""

from __future__ import annotations

import logging
from typing import Optional

from strata.graph.connectors import BaseConnector
from strata.models import Resource, ResourceStatus

logger = logging.getLogger(__name__)

# Resource types that are considered "free" (no direct cost)
FREE_RESOURCE_TYPES = {"aws_vpc", "aws_subnet", "aws_route_table", "aws_internet_gateway"}

# Resource types that are high-risk to delete
HIGH_RISK_TYPES = {
    "aws_db_instance",
    "aws_dynamodb_table",
    "aws_elasticache_cluster",
    "aws_eks_cluster",
}


class ResourceDiscovery:
    """Discovers and classifies all resources from a cloud connector."""

    def __init__(self, connector: BaseConnector) -> None:
        self.connector = connector
        self._resources: list[Resource] = []

    def discover(self, resource_types: Optional[list[str]] = None) -> list[Resource]:
        """Run full resource discovery."""
        logger.info("Starting resource discovery on provider=%s", self.connector.provider.value)
        raw = self.connector.list_resources(resource_types)
        self._resources = [self._classify(r) for r in raw]
        logger.info("Discovered %d resources", len(self._resources))
        return self._resources

    def _classify(self, resource: Resource) -> Resource:
        """Enrich resource with environment, owner, and cost classification."""
        # Derive environment from tags
        env_tag = resource.tag_value("env") or resource.tag_value("environment")
        if env_tag:
            resource.environment = env_tag.lower()

        # Derive owner from tags
        owner_tag = resource.tag_value("owner") or resource.tag_value("team")
        if owner_tag:
            resource.owner = owner_tag.lower()

        # Mark free resources
        if resource.resource_type in FREE_RESOURCE_TYPES:
            resource.cost_per_month = 0.0

        return resource

    def get_orphaned(self, days: int = 14) -> list[Resource]:
        """Return resources with no traffic for `days` days."""
        return [
            r
            for r in self._resources
            if r.is_orphaned(days) and r.status != ResourceStatus.TERMINATED
        ]

    def get_by_environment(self, env: str) -> list[Resource]:
        return [r for r in self._resources if r.environment == env]

    def get_by_type(self, resource_type: str) -> list[Resource]:
        return [r for r in self._resources if r.resource_type == resource_type]

    def get_untagged(self) -> list[Resource]:
        """Return resources with no tags (compliance risk)."""
        return [r for r in self._resources if not r.tags]

    def get_unmanaged(self) -> list[Resource]:
        """Return resources not tracked in IaC."""
        return [r for r in self._resources if not r.iac_managed]

    def summary(self) -> dict[str, int]:
        """Return a summary count by resource type."""
        counts: dict[str, int] = {}
        for r in self._resources:
            counts[r.resource_type] = counts.get(r.resource_type, 0) + 1
        return counts

    @property
    def resources(self) -> list[Resource]:
        return list(self._resources)

"""Blast Radius Calculator — simulate impact of changes before execution."""

from __future__ import annotations

import logging
from typing import Optional

from strata.graph.dag import CloudStateGraph
from strata.models import BlastRadiusResult, Resource, RiskLevel

logger = logging.getLogger(__name__)

# Resource types that are always high-risk to touch
CRITICAL_TYPES = {"aws_db_instance", "aws_dynamodb_table", "aws_eks_cluster", "aws_rds_cluster"}
HIGH_RISK_TYPES = {
    "aws_instance",
    "aws_elasticache_cluster",
    "aws_ecs_service",
    "aws_lambda_function",
}

# Estimated downtime in seconds per action type
DOWNTIME_ESTIMATES: dict[str, int] = {
    "delete": 0,
    "prune": 0,
    "revert": 30,
    "update": 60,
    "resize": 300,
}


class BlastRadiusCalculator:
    """
    Simulates the impact of a proposed change against the Cloud State Graph.

    Uses the DAG to trace all downstream dependents and assess risk before
    any autonomous action is taken.
    """

    def __init__(self, graph: CloudStateGraph) -> None:
        self.graph = graph

    def calculate(
        self,
        resource_id: str,
        action: str = "delete",
        traffic_window_hours: int = 72,
    ) -> BlastRadiusResult:
        """
        Calculate blast radius for a proposed action on a resource.

        Args:
            resource_id: The resource to act on.
            action: The proposed action (delete, prune, revert, update).
            traffic_window_hours: Hours to look back for recent traffic.

        Returns:
            BlastRadiusResult with risk assessment.
        """
        resource = self.graph.get_resource(resource_id)
        if resource is None:
            return BlastRadiusResult(
                target_resource_id=resource_id,
                action=action,
                affected_resources=[],
                affected_count=0,
                risk_level=RiskLevel.LOW,
                safe_to_proceed=True,
                simulation_notes=[
                    f"Resource {resource_id} not found in graph — may already be gone"
                ],
            )

        # Get all downstream dependents
        dependents = self.graph.get_dependents(resource_id)
        affected_count = len(dependents)

        notes: list[str] = []
        risk = RiskLevel.LOW

        # Check resource type risk
        if resource.resource_type in CRITICAL_TYPES:
            risk = RiskLevel.CRITICAL
            notes.append(
                f"⚠️  {resource.resource_type} is a critical data store — extreme caution required"
            )
        elif resource.resource_type in HIGH_RISK_TYPES:
            risk = max(risk, RiskLevel.HIGH, key=_risk_order)
            notes.append(f"⚠️  {resource.resource_type} is a high-risk resource type")

        # Check recent traffic
        if resource.last_traffic is not None:
            from datetime import datetime, timedelta

            delta = datetime.utcnow() - resource.last_traffic
            if delta.total_seconds() < traffic_window_hours * 3600:
                risk = max(risk, RiskLevel.HIGH, key=_risk_order)
                notes.append(
                    f"⚠️  Resource had traffic {delta.total_seconds() / 3600:.1f}h ago "
                    f"(within {traffic_window_hours}h window)"
                )

        # Check dependent count
        if affected_count > 10:
            risk = max(risk, RiskLevel.CRITICAL, key=_risk_order)
            notes.append(f"⚠️  {affected_count} downstream resources would be affected")
        elif affected_count > 3:
            risk = max(risk, RiskLevel.HIGH, key=_risk_order)
            notes.append(f"⚠️  {affected_count} downstream resources would be affected")
        elif affected_count > 0:
            risk = max(risk, RiskLevel.MEDIUM, key=_risk_order)
            notes.append(f"ℹ️  {affected_count} downstream resources may be affected")

        # Production environment check
        if resource.environment == "production":
            risk = max(risk, RiskLevel.HIGH, key=_risk_order)
            notes.append("⚠️  Resource is in production environment")

        # Determine if safe to proceed autonomously
        safe = risk not in (RiskLevel.CRITICAL,)
        if risk == RiskLevel.HIGH and action in ("delete", "prune"):
            safe = False
            notes.append("🛑 Human approval required for high-risk delete/prune")

        if not notes:
            notes.append("✅ No significant blast radius detected — safe to proceed")

        downtime = DOWNTIME_ESTIMATES.get(action, 0) * max(1, affected_count // 5)

        return BlastRadiusResult(
            target_resource_id=resource_id,
            action=action,
            affected_resources=dependents,
            affected_count=affected_count,
            risk_level=risk,
            safe_to_proceed=safe,
            simulation_notes=notes,
            estimated_downtime_seconds=downtime,
        )

    def batch_calculate(
        self, resource_ids: list[str], action: str = "delete"
    ) -> dict[str, BlastRadiusResult]:
        """Calculate blast radius for multiple resources."""
        return {rid: self.calculate(rid, action) for rid in resource_ids}


def _risk_order(risk: RiskLevel) -> int:
    return {RiskLevel.LOW: 0, RiskLevel.MEDIUM: 1, RiskLevel.HIGH: 2, RiskLevel.CRITICAL: 3}[risk]

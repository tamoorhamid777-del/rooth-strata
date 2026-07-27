"""Auto-Prune Engine — identify and safely terminate orphaned resources."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from strata.autopilot.blast_radius import BlastRadiusCalculator
from strata.graph.dag import CloudStateGraph
from strata.graph.discovery import ResourceDiscovery
from strata.models import AuditEntry, FinOpsReport, Resource, RiskLevel

logger = logging.getLogger(__name__)


@dataclass
class PruneResult:
    """Result of a prune operation on a single resource."""

    resource_id: str
    resource_name: str
    resource_type: str
    cost_per_month: float
    action_taken: str  # "pruned", "skipped", "requires_approval", "dry_run"
    reason: str = ""
    dry_run: bool = True
    timestamp: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "resource_id": self.resource_id,
            "resource_name": self.resource_name,
            "resource_type": self.resource_type,
            "cost_per_month": self.cost_per_month,
            "action_taken": self.action_taken,
            "reason": self.reason,
            "dry_run": self.dry_run,
            "timestamp": self.timestamp.isoformat(),
        }


class AutoPruneEngine:
    """
    Identifies orphaned/zombie resources and safely terminates them.

    Safety rules:
    - Always runs blast-radius check before any action
    - Resources with traffic in last 72h require human approval
    - Critical resources (RDS, DynamoDB) always require approval
    - Dry-run mode by default
    """

    def __init__(
        self,
        discovery: ResourceDiscovery,
        graph: CloudStateGraph,
        orphan_days: int = 14,
        traffic_window_hours: int = 72,
        dry_run: bool = True,
        require_approval_for_delete: bool = True,
    ) -> None:
        self.discovery = discovery
        self.graph = graph
        self.orphan_days = orphan_days
        self.traffic_window_hours = traffic_window_hours
        self.dry_run = dry_run
        self.require_approval_for_delete = require_approval_for_delete
        self._blast_calc = BlastRadiusCalculator(graph)
        self._audit_entries: list[AuditEntry] = []

    def scan(self) -> list[Resource]:
        """Identify all orphaned/zombie resources."""
        orphaned = self.discovery.get_orphaned(self.orphan_days)
        logger.info(
            "Found %d orphaned resources (no traffic for %d+ days)", len(orphaned), self.orphan_days
        )
        return orphaned

    def prune(self, resources: Optional[list[Resource]] = None) -> list[PruneResult]:
        """
        Prune orphaned resources after blast-radius verification.

        Args:
            resources: Specific resources to prune. If None, scans for orphans.

        Returns:
            List of PruneResult for each resource evaluated.
        """
        if resources is None:
            resources = self.scan()

        results: list[PruneResult] = []
        for resource in resources:
            result = self._evaluate_and_prune(resource)
            results.append(result)

        total_savings = sum(
            r.cost_per_month for r in results if r.action_taken in ("pruned", "dry_run")
        )
        logger.info(
            "Prune complete: %d evaluated, potential savings $%.2f/mo",
            len(results),
            total_savings,
        )
        return results

    def _evaluate_and_prune(self, resource: Resource) -> PruneResult:
        """Evaluate a single resource for pruning."""
        # Run blast-radius check
        blast = self._blast_calc.calculate(
            resource.id, action="prune", traffic_window_hours=self.traffic_window_hours
        )

        # Check if approval required
        if (
            blast.risk_level in (RiskLevel.CRITICAL, RiskLevel.HIGH)
            and self.require_approval_for_delete
        ):
            reason = f"Requires human approval (risk={blast.risk_level.value}): {'; '.join(blast.simulation_notes)}"
            self._log_audit(resource, "prune_skipped_approval", reason)
            return PruneResult(
                resource_id=resource.id,
                resource_name=resource.name,
                resource_type=resource.resource_type,
                cost_per_month=resource.cost_per_month,
                action_taken="requires_approval",
                reason=reason,
                dry_run=self.dry_run,
            )

        if not blast.safe_to_proceed:
            reason = f"Blast radius too high: {'; '.join(blast.simulation_notes)}"
            self._log_audit(resource, "prune_skipped_unsafe", reason)
            return PruneResult(
                resource_id=resource.id,
                resource_name=resource.name,
                resource_type=resource.resource_type,
                cost_per_month=resource.cost_per_month,
                action_taken="skipped",
                reason=reason,
                dry_run=self.dry_run,
            )

        # Safe to prune
        if self.dry_run:
            reason = f"[DRY RUN] Would prune — orphaned {self.orphan_days}+ days, ${resource.cost_per_month:.2f}/mo"
            self._log_audit(resource, "prune_dry_run", reason)
            return PruneResult(
                resource_id=resource.id,
                resource_name=resource.name,
                resource_type=resource.resource_type,
                cost_per_month=resource.cost_per_month,
                action_taken="dry_run",
                reason=reason,
                dry_run=True,
            )

        # Real prune (would call cloud API here)
        reason = (
            f"Pruned — orphaned {self.orphan_days}+ days, ${resource.cost_per_month:.2f}/mo saved"
        )
        logger.info("PRUNING resource %s (%s)", resource.name, resource.resource_type)
        self._log_audit(resource, "pruned", reason)
        return PruneResult(
            resource_id=resource.id,
            resource_name=resource.name,
            resource_type=resource.resource_type,
            cost_per_month=resource.cost_per_month,
            action_taken="pruned",
            reason=reason,
            dry_run=False,
        )

    def generate_finops_report(self, results: list[PruneResult]) -> FinOpsReport:
        """Generate a FinOps savings report from prune results."""
        all_resources = self.discovery.resources
        orphaned = self.scan()
        pruned = [r for r in results if r.action_taken in ("pruned", "dry_run")]
        total_savings = sum(r.cost_per_month for r in pruned)

        # Build Resource objects for pruned items
        pruned_resources: list[Resource] = []
        for pr in pruned:
            res = next((r for r in all_resources if r.id == pr.resource_id), None)
            if res:
                pruned_resources.append(res)

        return FinOpsReport(
            period="monthly",
            orphaned_resources=orphaned,
            pruned_resources=pruned_resources,
            total_monthly_savings=total_savings,
            total_resources_scanned=len(all_resources),
            zombie_count=len(orphaned),
        )

    def _log_audit(self, resource: Resource, action: str, reason: str) -> None:
        entry = AuditEntry(
            action=action,
            resource_id=resource.id,
            resource_name=resource.name,
            actor="strata-autopilot",
            outcome="success",
            details={"reason": reason, "cost_per_month": resource.cost_per_month},
            dry_run=self.dry_run,
        )
        self._audit_entries.append(entry)

    @property
    def audit_entries(self) -> list[AuditEntry]:
        return list(self._audit_entries)

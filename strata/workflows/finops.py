"""Workflow 2: Autonomous FinOps — Zero-Touch Cost Pruning.

Strata continuously analyzes CNSG for zombie resources →
Runs blast-radius simulation → Auto-terminates if safe →
Generates FinOps savings report.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime

from strata.autopilot.prune import AutoPruneEngine, PruneResult
from strata.graph.connectors import BaseConnector
from strata.graph.dag import CloudStateGraph
from strata.graph.discovery import ResourceDiscovery
from strata.models import FinOpsReport

logger = logging.getLogger(__name__)


@dataclass
class FinOpsPipelineResult:
    """Result of a FinOps pipeline run."""

    prune_results: list[PruneResult] = field(default_factory=list)
    finops_report: FinOpsReport = field(default_factory=FinOpsReport)
    ran_at: datetime = field(default_factory=datetime.utcnow)

    @property
    def total_pruned(self) -> int:
        return sum(1 for r in self.prune_results if r.action_taken in ("pruned", "dry_run"))

    @property
    def total_savings(self) -> float:
        return sum(
            r.cost_per_month for r in self.prune_results if r.action_taken in ("pruned", "dry_run")
        )

    def summary(self) -> str:
        dry = any(r.dry_run for r in self.prune_results)
        prefix = "[DRY RUN] " if dry else ""
        return (
            f"{prefix}FinOps Pipeline: {self.total_pruned} resource(s) pruned, "
            f"${self.total_savings:.2f}/mo savings"
        )


class FinOpsPipeline:
    """
    Autonomous FinOps Zero-Touch Cost Pruning Pipeline.

    Scans for zombie resources, verifies blast radius, and safely prunes
    orphaned infrastructure to reduce cloud spend.
    """

    def __init__(
        self,
        connector: BaseConnector,
        orphan_days: int = 14,
        traffic_window_hours: int = 72,
        dry_run: bool = True,
        require_approval_for_delete: bool = True,
    ) -> None:
        self.connector = connector
        self.discovery = ResourceDiscovery(connector)
        self.orphan_days = orphan_days
        self.traffic_window_hours = traffic_window_hours
        self.dry_run = dry_run
        self.require_approval_for_delete = require_approval_for_delete

    def run(self) -> FinOpsPipelineResult:
        """
        Run the full FinOps pipeline:
        1. Discover all resources
        2. Build dependency graph
        3. Identify orphaned resources
        4. Run blast-radius checks
        5. Prune safe orphans
        6. Generate savings report
        """
        logger.info(
            "Starting FinOps Pipeline (dry_run=%s, orphan_days=%d)", self.dry_run, self.orphan_days
        )

        # Step 1: Discover
        resources = self.discovery.discover()

        # Step 2: Build graph
        graph = CloudStateGraph()
        graph.build(resources)

        # Step 3-5: Prune
        prune_engine = AutoPruneEngine(
            discovery=self.discovery,
            graph=graph,
            orphan_days=self.orphan_days,
            traffic_window_hours=self.traffic_window_hours,
            dry_run=self.dry_run,
            require_approval_for_delete=self.require_approval_for_delete,
        )
        prune_results = prune_engine.prune()

        # Step 6: Report
        finops_report = prune_engine.generate_finops_report(prune_results)

        result = FinOpsPipelineResult(
            prune_results=prune_results,
            finops_report=finops_report,
        )
        logger.info(result.summary())
        return result

    def render_report(self, result: FinOpsPipelineResult) -> str:
        """Render a human-readable FinOps report."""
        report = result.finops_report
        dry = any(r.dry_run for r in result.prune_results)
        prefix = "[DRY RUN] " if dry else ""

        lines = [
            f"{prefix}FinOps Report — {report.generated_at.strftime('%Y-%m-%d')}",
            "=" * 60,
            f"Resources scanned:  {report.total_resources_scanned}",
            f"Zombie resources:   {report.zombie_count}",
            f"Pruned/would prune: {result.total_pruned}",
            f"Monthly savings:    ${result.total_savings:.2f}",
            f"Annual savings:     ${result.total_savings * 12:.2f}",
            "",
        ]

        if result.prune_results:
            lines.append("Resource Actions:")
            lines.append("-" * 40)
            for pr in result.prune_results:
                emoji = {
                    "pruned": "✅",
                    "dry_run": "🔵",
                    "skipped": "⏭️",
                    "requires_approval": "🔐",
                }.get(pr.action_taken, "•")
                lines.append(
                    f"  {emoji} {pr.resource_name} ({pr.resource_type}) "
                    f"${pr.cost_per_month:.2f}/mo — {pr.action_taken}"
                )
                if pr.reason:
                    lines.append(f"     {pr.reason}")

        return "\n".join(lines)

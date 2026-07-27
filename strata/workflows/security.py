"""Workflow 3: Security Blast-Radius Auto-Containment.

Integrates with CIS AWS Foundations → Detects security violations →
Auto-reverts within 500ms → Alerts security team.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from strata.autopilot.blast_radius import BlastRadiusCalculator
from strata.autopilot.revert import AutoRevertEngine, RevertResult
from strata.graph.connectors import BaseConnector
from strata.graph.dag import CloudStateGraph
from strata.graph.discovery import ResourceDiscovery
from strata.models import SecurityViolation

logger = logging.getLogger(__name__)


@dataclass
class SecurityPipelineResult:
    """Result of a security pipeline run."""

    violations: list[SecurityViolation] = field(default_factory=list)
    revert_results: list[RevertResult] = field(default_factory=list)
    security_report: str = ""
    ran_at: datetime = field(default_factory=datetime.utcnow)

    @property
    def total_violations(self) -> int:
        return len(self.violations)

    @property
    def total_reverted(self) -> int:
        return sum(1 for r in self.revert_results if r.reverted)

    @property
    def critical_count(self) -> int:
        from strata.models import RiskLevel

        return sum(1 for v in self.violations if v.severity == RiskLevel.CRITICAL)

    def summary(self) -> str:
        dry = any(r.dry_run for r in self.revert_results)
        prefix = "[DRY RUN] " if dry else ""
        return (
            f"{prefix}Security Pipeline: {self.total_violations} violation(s) detected "
            f"({self.critical_count} critical), {self.total_reverted} auto-reverted"
        )


class SecurityPipeline:
    """
    Security Blast-Radius Auto-Containment Pipeline.

    Runs CIS baseline scans, calculates blast radius for each violation,
    and auto-reverts dangerous configurations within milliseconds.
    """

    def __init__(
        self,
        connector: BaseConnector,
        dry_run: bool = True,
        auto_revert: bool = True,
        alert_webhook: Optional[str] = None,
        iac_state: Optional[dict] = None,
    ) -> None:
        self.connector = connector
        self.discovery = ResourceDiscovery(connector)
        self.dry_run = dry_run
        self.auto_revert = auto_revert
        self.alert_webhook = alert_webhook
        self.iac_state = iac_state

    def run(self) -> SecurityPipelineResult:
        """
        Run the full security pipeline:
        1. Discover all resources
        2. Build dependency graph
        3. Run CIS baseline scan
        4. Calculate blast radius for each violation
        5. Auto-revert violations
        6. Send alerts
        7. Generate report
        """
        logger.info(
            "Starting Security Pipeline (dry_run=%s, auto_revert=%s)",
            self.dry_run,
            self.auto_revert,
        )

        # Step 1: Discover
        resources = self.discovery.discover()
        resources_by_id = {r.id: r for r in resources}

        # Step 2: Build graph
        graph = CloudStateGraph()
        graph.build(resources)

        # Step 3: CIS scan
        revert_engine = AutoRevertEngine(
            dry_run=self.dry_run,
            auto_revert=self.auto_revert,
            alert_webhook=self.alert_webhook,
        )
        violations = revert_engine.scan(resources)

        # Step 4: Blast radius for each violation
        blast_calc = BlastRadiusCalculator(graph)
        for violation in violations:
            blast = blast_calc.calculate(violation.resource_id, action="revert")
            logger.info(
                "Violation %s on %s: blast_radius=%d, risk=%s",
                violation.rule_id,
                violation.resource_name,
                blast.affected_count,
                blast.risk_level.value,
            )

        # Step 5: Auto-revert
        revert_results = revert_engine.revert(violations, resources_by_id, self.iac_state)

        # Step 6: Generate report
        security_report = revert_engine.generate_security_report(violations)

        result = SecurityPipelineResult(
            violations=violations,
            revert_results=revert_results,
            security_report=security_report,
        )
        logger.info(result.summary())
        return result

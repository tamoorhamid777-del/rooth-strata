"""Workflow 1: Hotfix-to-Code Pipeline.

Developer makes emergency console change → Strata detects drift →
Reverse-IaC engine generates Terraform code → Auto-opens PR in GitHub.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from strata.graph.connectors import BaseConnector
from strata.graph.diff import GraphDiffEngine
from strata.graph.discovery import ResourceDiscovery
from strata.models import DriftItem, IaCFormat, Resource
from strata.synthesis.autopr import AutoPRPipeline, PRResult
from strata.synthesis.codegen import ReverseIaCGenerator

logger = logging.getLogger(__name__)


@dataclass
class HotfixPipelineResult:
    """Result of a hotfix-to-code pipeline run."""

    drift_items: list[DriftItem] = field(default_factory=list)
    pr_results: list[PRResult] = field(default_factory=list)
    drift_report: str = ""
    pr_report: str = ""
    ran_at: datetime = field(default_factory=datetime.utcnow)

    @property
    def total_drift(self) -> int:
        return len(self.drift_items)

    @property
    def total_prs(self) -> int:
        return sum(1 for r in self.pr_results if r.success)

    def summary(self) -> str:
        return (
            f"Hotfix Pipeline: {self.total_drift} drift item(s) detected, "
            f"{self.total_prs} PR(s) {'would be ' if any(r.dry_run for r in self.pr_results) else ''}created"
        )


class HotfixPipeline:
    """
    Hotfix-to-Code Pipeline.

    Detects emergency console changes and automatically generates IaC PRs
    to keep the repository in sync with production.
    """

    def __init__(
        self,
        connector: BaseConnector,
        iac_path: str = ".",
        github_token: str = "",
        github_repo: str = "",
        fmt: IaCFormat = IaCFormat.TERRAFORM,
        dry_run: bool = True,
    ) -> None:
        self.connector = connector
        self.discovery = ResourceDiscovery(connector)
        self.diff_engine = GraphDiffEngine()
        self.codegen = ReverseIaCGenerator()
        self.auto_pr = AutoPRPipeline(
            repo_path=iac_path,
            github_token=github_token,
            github_repo=github_repo,
            fmt=fmt,
            dry_run=dry_run,
        )
        self.dry_run = dry_run

    def run(self, iac_state: Optional[dict] = None) -> HotfixPipelineResult:
        """
        Run the full hotfix pipeline:
        1. Discover live resources
        2. Detect drift vs IaC state
        3. Generate IaC code for drifted resources
        4. Open PRs (or simulate in dry-run)
        """
        logger.info("Starting Hotfix-to-Code Pipeline (dry_run=%s)", self.dry_run)

        # Step 1: Discover
        resources = self.discovery.discover()
        resources_by_id = {r.id: r for r in resources}

        # Step 2: Detect drift
        drift_items = self.diff_engine.detect_drift(resources, iac_state)
        drift_report = self.diff_engine.generate_report(drift_items)

        # Step 3 & 4: Generate IaC + open PRs
        pr_results = self.auto_pr.process_drift(drift_items, resources_by_id)
        pr_report = self.auto_pr.generate_report(pr_results)

        result = HotfixPipelineResult(
            drift_items=drift_items,
            pr_results=pr_results,
            drift_report=drift_report,
            pr_report=pr_report,
        )
        logger.info(result.summary())
        return result

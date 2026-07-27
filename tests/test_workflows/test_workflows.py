"""Tests for all three developer workflows."""

import pytest

from strata.graph.connectors import MockConnector
from strata.workflows.finops import FinOpsPipeline
from strata.workflows.hotfix import HotfixPipeline
from strata.workflows.security import SecurityPipeline


class TestHotfixPipeline:
    def test_run_returns_result(self):
        pipeline = HotfixPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run()
        assert result.total_drift >= 0
        assert isinstance(result.drift_report, str)
        assert isinstance(result.pr_report, str)

    def test_run_detects_unmanaged_resources(self):
        pipeline = HotfixPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run()
        assert result.total_drift >= 3  # At least 3 unmanaged resources

    def test_run_generates_prs_dry_run(self):
        pipeline = HotfixPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run()
        assert result.total_prs >= 1

    def test_run_drift_report_not_empty(self):
        pipeline = HotfixPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run()
        assert len(result.drift_report) > 0

    def test_summary(self):
        pipeline = HotfixPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run()
        summary = result.summary()
        assert "Hotfix Pipeline" in summary

    def test_run_with_empty_iac_state(self):
        pipeline = HotfixPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run(iac_state={})
        # All resources are "new" when IaC state is empty
        assert result.total_drift >= 8


class TestFinOpsPipeline:
    def test_run_returns_result(self):
        pipeline = FinOpsPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run()
        assert result.total_pruned >= 0
        assert result.total_savings >= 0

    def test_run_finds_orphaned(self):
        pipeline = FinOpsPipeline(connector=MockConnector(), orphan_days=14, dry_run=True)
        result = pipeline.run()
        assert result.finops_report.zombie_count >= 2

    def test_run_calculates_savings(self):
        pipeline = FinOpsPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run()
        assert result.total_savings >= 0

    def test_render_report(self):
        pipeline = FinOpsPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run()
        report = pipeline.render_report(result)
        assert "FinOps Report" in report
        assert "DRY RUN" in report

    def test_summary(self):
        pipeline = FinOpsPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run()
        summary = result.summary()
        assert "FinOps Pipeline" in summary

    def test_finops_report_has_stats(self):
        pipeline = FinOpsPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run()
        assert result.finops_report.total_resources_scanned >= 8
        assert result.finops_report.period == "monthly"


class TestSecurityPipeline:
    def test_run_returns_result(self):
        pipeline = SecurityPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run()
        assert result.total_violations >= 1

    def test_run_detects_cis_violations(self):
        pipeline = SecurityPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run()
        # CIS-4.3 (database port open) is HIGH; CIS-4.1/4.2 (SSH/RDP) would be CRITICAL
        # At least one HIGH or CRITICAL violation expected
        from strata.models import RiskLevel

        high_or_critical = sum(
            1 for v in result.violations if v.severity in (RiskLevel.HIGH, RiskLevel.CRITICAL)
        )
        assert high_or_critical >= 1

    def test_run_auto_reverts(self):
        pipeline = SecurityPipeline(connector=MockConnector(), dry_run=True, auto_revert=True)
        result = pipeline.run()
        assert result.total_reverted >= 1

    def test_run_no_revert_when_disabled(self):
        pipeline = SecurityPipeline(connector=MockConnector(), dry_run=True, auto_revert=False)
        result = pipeline.run()
        assert result.total_reverted == 0

    def test_security_report_not_empty(self):
        pipeline = SecurityPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run()
        assert len(result.security_report) > 0
        assert "Security Scan Report" in result.security_report

    def test_summary(self):
        pipeline = SecurityPipeline(connector=MockConnector(), dry_run=True)
        result = pipeline.run()
        summary = result.summary()
        assert "Security Pipeline" in summary
